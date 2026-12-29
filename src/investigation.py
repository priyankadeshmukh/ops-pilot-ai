"""Run a durable, bounded LangGraph investigation over synthetic read-only tools."""

import json
import math
import re
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Literal, TypedDict
from uuid import uuid4

from langgraph.types import Command, interrupt
from langgraph.graph import END, START, StateGraph
from langsmith import tracing_context

from src.agent_model import FINISH_TOOL, RESPONSE_ERRORS, AgentModel, Allowance, Call, Finish
from src.agent_tools import build_tools
from src.chat_model import ChatModel, Usage
from src.data_loader import DEFAULT_SNAPSHOT
from src.investigation_trace import MeteredRouter, project
from src.escalation import Decision, Ticket, canonical, propose
from src.investigation_store import checkpoint_store, consume_claim, issue_claim, record_review
from src.embeddings import IndexFailure, OpenRouter, screen_embedding
from src.knowledge_index import DEFAULT_STORE, KnowledgeIndex
from src.retrieval import normalise_query
from src.troubleshooting import _UNSAFE

KINDS = {"get_incident": "incident_fact", "get_incident_analytics": "computed_analytics",
         "search_similar_incidents": "historical_similarity", "search_knowledge_base": "knowledge"}
Outcome = Literal["completed", "clarification_required", "escalation_recommended",
                  "insufficient_evidence", "controlled_failure", "awaiting_approval",
                  "ticket_created", "escalation_rejected"]


@dataclass(frozen=True)
class Limits:
    """Host ceilings for logical decisions, tool executions, seconds and tokens."""

    iterations: int = 6
    calls: int = 5
    seconds: float = 60
    tokens: int = 96_000
    output: int = 512

    def __post_init__(self) -> None:
        """Reject unbounded or invalid settings before starting any work."""
        if (any(type(n) is not int or n < 1 for n in
                (self.iterations, self.tokens, self.output))
                or type(self.calls) is not int or self.calls < 0
                or self.output > 2048 or type(self.seconds) not in (float, int)
                or not math.isfinite(self.seconds) or self.seconds <= 0):
            raise ValueError("Invalid investigation limits")


class State(TypedDict):
    """Private per-run state. Credentials and provider clients stay outside checkpoints."""

    trace_id: str
    trace_events: list[dict]
    settings: dict
    mode: str
    tokens_left: int
    active_seconds: float
    attempts: list[dict]
    control_ids: list[str]
    messages: list[dict]
    pending: dict | None
    steps: list[dict]
    iterations: int
    outcome: Outcome | None
    reason: str
    proposed_ticket: Ticket | None
    ticket_id: str | None
    history: list[str]


class Investigation(TypedDict):
    """Local evidence and accounting. Never display or log the resume_token field."""

    outcome: Outcome
    reason: str
    proposed_ticket: Ticket | None
    ticket_id: str | None
    history: list[str]
    evidence_status: Literal["none", "tool_evidence_only", "completed_with_evidence"]
    thread_id: str
    resume_token: str | None
    correlation_id: str
    steps: list[dict]
    iterations: int
    tokens_reserved: int
    chat_attempts: list[dict]
    elapsed_ms: float
    trace: dict


def _validate_evidence(call: Call, result: dict) -> None:
    """Check nonempty results and provenance before recording a successful step.

    Args:
        call: The validated read-only request.
        result: Screened local tool output.

    Raises:
        IndexFailure: If a success lacks evidence or contradicts the requested ID.
    """
    if result.get("status") == "empty":
        return
    if result.get("status") != "ok" or not result.get("source"):
        raise IndexFailure("evidence_invalid")
    knowledge = call.name == "search_knowledge_base"
    if result["source"] != ("knowledge_base" if knowledge else "data/incidents.csv"):
        raise IndexFailure("evidence_invalid")
    if call.name == "get_incident_analytics":
        count = result.get("metrics", {}).get("kpis", {}).get("total")
        if type(count) is not int or count < 1 or result.get("snapshot") != DEFAULT_SNAPSHOT.isoformat():
            raise IndexFailure("evidence_invalid")
        return
    items = result.get("items")
    if not isinstance(items, list) or not items or not all(
            isinstance(row, dict) and row.get("evidence_id") for row in items):
        raise IndexFailure("evidence_invalid")
    if call.name == "search_knowledge_base":
        if not result.get("revision") or not all(row.get("citation") and row.get("chunk_id")
                                                for row in items):
            raise IndexFailure("evidence_invalid")
    elif any(row["evidence_id"] != row.get("incident_id") for row in items):
        raise IndexFailure("evidence_invalid")
    elif call.name == "get_incident" and (
            len(items) != 1 or items[0]["incident_id"] != call.arguments["incident_id"]):
        raise IndexFailure("evidence_id_mismatch")
    elif not knowledge and result.get("snapshot") != DEFAULT_SNAPSHOT.isoformat():
        raise IndexFailure("evidence_invalid")


def _public_step(call: Call, result: dict) -> dict:
    """Keep citation metadata but omit unverified procedures from public results.

    Args:
        call: Validated request whose ID ties the answer to its source.
        result: Allowlisted tool result.

    Returns:
        A typed evidence category with its original reference and query scope.
    """
    kind = KINDS[call.name]
    if kind == "knowledge":
        result = {**result, "items": [{k: v for k, v in item.items() if k != "text"}
                                     for item in result["items"]]}
    if kind == "computed_analytics" and result["status"] == "ok":
        result = {**result, "evidence_id": "analytics:" + call.id}
    return {"call_id": call.id, "tool": call.name, "kind": kind,
            "filters": {k: v for k, v in call.arguments.items() if k not in ("query", "symptoms")},
            "result": result}


_INCIDENT = re.compile(r"\bINC-[0-9]{4}-[0-9]{4}\b")
# Only clear singular status requests bypass the model. Aggregate analytics
# and symptom searches can proceed without identifying a specific record.
_STATUS_REQUEST = re.compile(
    r"\bstatus (?:of|for|on) (?:the |this |that |my |our |an )?(?:current |latest )?incident\b"
    r"|\b(?:the |this |that |my |our )incident(?:'s)? (?:current )?status(?=[?.!]*$)"
    r"|\bis (?:the |this |that |my |our )incident (?:still )?(?:open|resolved|closed)\b", re.I)


def _lookup_supported(state: State, identity: str, questions: list[str]) -> bool:
    """Check lookup provenance before accepting a model call into a checkpoint.

    Args:
        state: Current thread with validated tool steps and paired native requests.
        identity: Exact schema-validated incident ID.
        questions: Screened user turns only.

    Returns:
        True for user IDs or structured historical records grounded in user scope.
        Free text, citations, model IDs and failed calls cannot introduce IDs.
    """
    if any(identity in _INCIDENT.findall(question.upper()) for question in questions):
        return True
    searches = {call["id"]: call["function"]["arguments"]
                for message in state["messages"] for call in message.get("tool_calls", [])
                if call["function"]["name"] == "search_similar_incidents"}
    for step in state["steps"]:
        result = step["result"]
        if step["kind"] != "historical_similarity" or result["status"] != "ok":
            continue
        if not any(row["incident_id"] == identity == row["evidence_id"] for row in result["items"]):
            continue
        # Symptoms are deliberately absent from public filters. Read only the
        # validated search parameters paired with this successful result.
        args = json.loads(searches.get(step["call_id"], "{}"))
        scope = args.get("service") or args.get("symptoms")
        if scope and any(re.search(r"(?<!\w)" + re.escape(scope.strip()) + r"(?!\w)",
                                   question, re.I) for question in questions):
            return True
    return False


def _completion_gap(question: str, steps: list[dict]) -> str:
    """Check evidence prerequisites independently of the model's disposition.

    Args:
        question: Screened user request.
        steps: Validated local investigation results, excluding the control call.

    Returns:
        A safe reason for withholding completion or an empty string.
    """
    successful = [s for s in steps if s["result"]["status"] == "ok"]
    if not successful:
        return "no_evidence"
    requested = set(_INCIDENT.findall(question.upper()))
    confirmed = {s["result"]["items"][0]["incident_id"] for s in successful
                 if s["kind"] == "incident_fact"}
    if requested - confirmed:
        return "missing_incident_evidence"
    for step in successful:
        if step["kind"] == "knowledge":
            result = step["result"]
            if result["freshness"]["stale"] is not False or set(result["flags"]) & {
                "possible_conflict", "missing_information", "ambiguous_identifier",
                "missing_identifier", "missing_authority",
            }:
                return "knowledge_unverified"
    return ""


def investigate(question: str, *, authorised_synthetic: bool = False,
                model: AgentModel | None = None, index: KnowledgeIndex | None = None,
                limits: Limits = Limits(), mode: str = "quality") -> Investigation:
    """Start a synthetic investigation on a new private SQLite thread.

    Args:
        question: Synthetic question only. Never supply dashboard records or uploads.
        authorised_synthetic: Explicit host permission for model and embedding calls.
        model: Optional trusted native adapter, normally built from local settings.
        index: Trusted published index sharing the model spend directory.
        limits: Cumulative ceilings including retries and clarification turns.
        mode: Host-selected retrieval mode.

    Returns:
        Structured findings or a safe disposition. No action is executed.
        Authorised requests can incur charges recorded in the shared ledger.
    """
    return _run(question, uuid4().hex, None, authorised_synthetic, model, index, limits, mode)


def resume_investigation(thread_id: str, clarification: str, *, resume_token: str,
                         authorised_synthetic: bool = False, model: AgentModel | None = None,
                         index: KnowledgeIndex | None = None) -> Investigation:
    """Continue a specific clarification pause with fresh synthetic-data consent.

    Args:
        thread_id: Random ID returned by the original investigation.
        clarification: Screened synthetic response to the clarification request.
        resume_token: One-time secret from the matching pause. Never log this value.
        authorised_synthetic: Explicit permission for this continuation only.
        model: Trusted adapter, normally configured from the environment.
        index: Original trusted storage location, including the shared ledger.

    Returns:
        Cumulative results or a redacted failure. A valid continuation consumes
        the pause token before dispatch and may incur additional provider charges.
    """
    if not isinstance(resume_token, str) or not re.fullmatch("[0-9a-f]{64}", resume_token):
        resume_token = ""
    return _run(clarification, thread_id, resume_token, authorised_synthetic,
                model, index, Limits(), "quality")


def decide_escalation(thread_id: str, *, decision: Decision, ticket: Ticket,
                      resume_token: str, directory: Path = DEFAULT_STORE) -> Investigation:
    """Submit a human decision for one exact local proposal from a trusted host.

    Args:
        thread_id: Server-generated ID of the waiting investigation.
        decision: Explicit approve or reject choice, never taken from model input.
        ticket: Complete payload shown to the human, without edits.
        resume_token: Private single-use capability issued for this proposal.
        directory: Trusted host storage, never a model-supplied path.

    Returns:
        Final local receipt or redacted failure. Approval may create one
        simulated SQLite ticket. No provider or real ticketing service is used.
    """
    return _run("", thread_id, resume_token, False, None, None, Limits(), "quality",
                review=(decision, ticket, directory))


def _run(question: str, thread_id: str, token: str | None, authorised_synthetic: bool,
         model: AgentModel | None, index: KnowledgeIndex | None, limits: Limits,
         mode: str, *, review: tuple[Decision, Ticket, Path] | None = None) -> Investigation:
    """Run one active segment with a fresh graph and the thread's saved limits.

    Args:
        question: Initial question or synthetic clarification.
        thread_id: Host-generated thread identifier.
        token: None for a new thread, otherwise a single-use resume capability.
        authorised_synthetic: Consent for this segment only.
        model: Optional host model adapter.
        index: Optional private index.
        limits: Initial ceilings, restored from storage on resume.
        mode: Initial retrieval mode, restored on resume.
        review: Local host decision, exact proposal and private storage path.

    Returns:
        Safe evidence and cumulative counters. A pause also returns a secret
        capability that the host must keep separate from displays and logs.
    """
    started = time.monotonic()
    correlation = uuid4().hex
    allowance = Allowance(started + limits.seconds, limits.tokens)
    elapsed_before = 0.0
    next_token = None
    trace_id = uuid4().hex
    events: list[dict] = []
    initial: State = {"trace_id": trace_id, "trace_events": [], "messages": [], "pending": None,
                      "steps": [], "iterations": 0,
                      "outcome": None, "reason": "", "settings": asdict(limits), "mode": mode,
                      "tokens_left": limits.tokens, "active_seconds": 0.0, "attempts": [],
                      "control_ids": [], "ticket_id": None, "history": [], "proposed_ticket": None}

    def finish(state: State, failure: str = "") -> Investigation:
        """Project safe local findings and attempt metrics outside the graph."""
        outcome = "controlled_failure" if failure else state["outcome"] or "controlled_failure"
        has_evidence = any(step["result"]["status"] == "ok" for step in state["steps"])
        elapsed = round((elapsed_before + time.monotonic() - started) * 1000, 2)
        if failure == "checkpoint_failure":
            events.append({"event": "checkpoint", "status": "failed"})
        trace = project(trace_id, events, outcome, failure or state["reason"], elapsed,
                        limits.tokens - allowance.remaining)
        return Investigation(trace=trace, outcome=outcome, thread_id=thread_id, resume_token=next_token,
                             proposed_ticket=state.get("proposed_ticket"), ticket_id=state.get("ticket_id"),
                             history=state.get("history", []),
                             evidence_status=("completed_with_evidence" if outcome == "completed"
                                              else "tool_evidence_only" if has_evidence else "none"),
                             reason=failure or state["reason"], steps=state["steps"],
                             iterations=state["iterations"], correlation_id=correlation,
                             tokens_reserved=limits.tokens - allowance.remaining,
                             chat_attempts=[asdict(event) for event in allowance.events],
                             elapsed_ms=elapsed)

    if not isinstance(thread_id, str) or not re.fullmatch("[0-9a-f]{32}", thread_id):
        thread_id = ""
        return finish(initial, "invalid_resume")
    if review is not None:
        decision, submitted, directory = review
        if (type(decision) is not str or decision not in ("approve", "reject")
                or not isinstance(token, str) or not re.fullmatch("[0-9a-f]{64}", token)):
            return finish(initial, "invalid_review")
        try:
            reviewed = canonical(submitted)
        except (TypeError, ValueError, RecursionError):
            return finish(initial, "invalid_review")
    else:
        if token == "":
            return finish(initial, "invalid_resume")
        if authorised_synthetic is not True:
            return finish(initial, "consent_required")
        try:
            text = normalise_query(question)
            screen_embedding(question, "", correlation)
            if _UNSAFE.search(text):
                return finish(initial, "invalid_question")
        except (ValueError, IndexFailure):
            return finish(initial, "invalid_question")
    last_safe = initial
    failure_code = "investigation_failed"
    try:
        if review is None:
            adapter = model or AgentModel(ChatModel.configured())
            db = index or KnowledgeIndex(OpenRouter.configured())
            directory = db.directory
            keys = tuple(k for k in (adapter.config.key, db.adapter.key) if k)
            if any(k in text for k in keys) or (token and token in text):
                return finish(initial, "invalid_question")
            initial["messages"] = [{"role": "user", "content": text}]
        # Clients and consent are scoped to this invocation, never deserialised.

        def decide(state: State) -> dict:
            """Ask for one dynamic decision, rejecting duplicate IDs before dispatch."""
            if state["iterations"] >= limits.iterations:
                return {"outcome": "controlled_failure", "reason": "iteration_limit"}
            update = {"iterations": state["iterations"] + 1}
            try:
                # A clarification can outlive its knowledge revision or scan.
                # Check before re-sending saved evidence to a paid provider.
                if token is not None:
                    revisions = {s["result"]["revision"] for s in state["steps"]
                                 if s["kind"] == "knowledge" and s["result"]["status"] == "ok"}
                    if revisions:
                        try:
                            with db.reader() as snapshot:
                                if revisions != {snapshot.revision}:
                                    return {"outcome": "insufficient_evidence", "reason": "revision_changed"}
                                if db.freshness(snapshot.revision)["stale"] is not False:
                                    return {"outcome": "insufficient_evidence", "reason": "knowledge_unverified"}
                        except Exception:
                            return {"outcome": "controlled_failure", "reason": "knowledge_unverified"}
                allowance.seconds()
                questions = [m["content"] for m in state["messages"] if m["role"] == "user"]
                if (_STATUS_REQUEST.search(questions[0])
                        and not any(_INCIDENT.search(q.upper()) for q in questions)):
                    return {"outcome": "clarification_required", "reason": "incident"}
                last = update["iterations"] == limits.iterations
                exhausted = len(state["steps"]) >= limits.calls
                available = {} if last or exhausted else registry
                choice = adapter.decide(state["messages"], available, directory=db.directory,
                                        correlation=correlation, allowance=allowance,
                                        output=limits.output, authorised_synthetic=True)
                if choice.id in state["control_ids"] or any(
                        s["call_id"] == choice.id for s in state["steps"]):
                    raise IndexFailure("duplicate_call_id")
                if choice.name != FINISH_TOOL:
                    if exhausted or last:
                        raise IndexFailure("tool_limit" if exhausted else "iteration_limit")
                    # A fresh provider ID must not cause a repeated request to
                    # rerun a completed lookup or pay twice for the same query.
                    schema = registry[choice.name].get_input_schema()
                    requested = schema.model_validate(choice.arguments)
                    if choice.name == "get_incident" and not _lookup_supported(
                            state, requested.incident_id, questions):
                        # Reject the proposed ID before persisting arguments or
                        # allowing a lookup, even if the number happens to exist.
                        return {**update, "outcome": "clarification_required", "reason": "incident"}
                    for message in state["messages"]:
                        for prior in message.get("tool_calls", []):
                            fn = prior["function"]
                            if (fn["name"] == choice.name and
                                    schema.model_validate_json(fn["arguments"]) == requested):
                                raise IndexFailure("duplicate_tool_request")
                if any(k in value for value in (choice.id, *choice.arguments.values())
                       if isinstance(value, str) for k in keys):
                    raise IndexFailure("invalid_tool_call")
                return {**update, "pending": choice.model_dump()}
            except IndexFailure as exc:
                # Do not expose arbitrary exception text from injected transports.
                reason = str(exc)
                if reason == "unknown_tool" and (exhausted or last):
                    reason = "tool_limit" if exhausted else "iteration_limit"
                allowed = RESPONSE_ERRORS | {
                    "invalid_chat_configuration", "unsafe_payload", "token_limit", "time_limit",
                    "budget_exceeded", "tool_limit", "duplicate_call_id", "transport_failure",
                    "model_cost_exceeded", "settlement_failed", "iteration_limit", "duplicate_tool_request",
                }
                if reason not in allowed and not (reason.startswith("http_") and
                                                  len(reason) == 8 and reason[5:].isdigit()):
                    reason = "model_failure"
                return {**update, "outcome": "controlled_failure", "reason": reason}
            except Exception:
                return {**update, "outcome": "controlled_failure", "reason": "model_failure"}

        def validate_finish(state: State) -> dict:
            """Validate the one terminal decision locally without executing a tool.

            Args:
                state: Graph state with a screened native control call.

            Returns:
                Final disposition and safe reason. Existing steps remain intact.
            """
            try:
                allowance.seconds()
                call = Call.model_validate(state["pending"])
                if call.name != FINISH_TOOL:
                    raise ValueError("Unexpected control")
                decision = Finish.model_validate(call.arguments)
            except IndexFailure:
                return {"pending": None, "outcome": "controlled_failure", "reason": "time_limit"}
            except ValueError:
                return {"pending": None, "outcome": "controlled_failure",
                        "reason": "final_schema_invalid"}
            reason = ""
            outcome = decision.outcome
            if outcome == "completed":
                questions = " ".join(m["content"] for m in state["messages"] if m["role"] == "user")
                reason = _completion_gap(questions, state["steps"])
                if reason:
                    outcome = "insufficient_evidence"
            elif outcome == "clarification_required":
                reason = decision.need
            elif outcome == "escalation_recommended":
                latest = next(m["content"] for m in reversed(state["messages"]) if m["role"] == "user")
                proposal = propose(thread_id, latest, state["steps"])
                if proposal is not None:
                    return {"pending": None, "outcome": "awaiting_approval", "reason": "human_review",
                            "proposed_ticket": proposal, "history": ["proposed"],
                            "control_ids": [*state["control_ids"], call.id]}
                outcome = "insufficient_evidence"
                reason = "escalation_not_justified"
            return {"pending": None, "outcome": outcome, "reason": reason,
                    "control_ids": [*state["control_ids"], call.id]}

        def execute(state: State) -> dict:
            """Execute a validated call and pair its native assistant and tool messages."""
            try:
                call = Call.model_validate(state["pending"])
                if len(state["steps"]) >= limits.calls:
                    raise IndexFailure("tool_limit")
                if state["iterations"] >= limits.iterations:
                    raise IndexFailure("iteration_limit")
                tool = registry[call.name]
                tool.get_input_schema().model_validate(call.arguments)
                left = allowance.seconds()
                if call.name == "search_knowledge_base" and mode != "bm25":
                    # Budget every possible embedding attempt without touching the
                    # billing ledger. The existing adapter handles actual USD spend.
                    allowance.charge((len(call.arguments["query"].encode()) + 32)
                                     * (1 + db.adapter.retries))
                    settings = {f.name: getattr(db.adapter, f.name) for f in fields(OpenRouter) if f.init}
                    settings["timeout_seconds"] = min(left, db.adapter.timeout_seconds)
                    bounded = MeteredRouter(**settings, events=events, remaining=allowance.seconds)
                    local = KnowledgeIndex(bounded, db.directory)
                    tool = next(t for t in build_tools(index=local, authorised_synthetic=True,
                                                       mode=mode) if t.name == call.name)
                data = tool.invoke(call.arguments)
                allowance.seconds()
                if data["status"] == "error":
                    code = data.get("code")
                    if code in {"revision_changed", "blocked_evidence", "budget_exceeded", "output_limit"}:
                        raise IndexFailure(code)
                    raise IndexFailure("tool_failure")
                _validate_evidence(call, data)
                if "revision" in data and any(s["result"].get("revision", data["revision"])
                                              != data["revision"] for s in state["steps"]):
                    raise IndexFailure("revision_changed")
                content = json.dumps(data, ensure_ascii=False)
                # Screen structured JSON for secrets without interpreting its
                # field separators as a CSV upload. Tools screen passages separately.
                screen_embedding("", adapter.config.key, correlation, header=content)
                if any(k in content for k in keys):
                    raise IndexFailure("unsafe_payload")
                request = {"id": call.id, "type": "function", "function": {
                    "name": call.name, "arguments": json.dumps(call.arguments)}}
                messages = [*state["messages"], {"role": "assistant", "tool_calls": [request],
                                                  "content": None},
                            {"role": "tool", "tool_call_id": call.id, "content": content}]
                steps = [*state["steps"], _public_step(call, data)]
                update = {"pending": None, "messages": messages, "steps": steps}
                if call.name == "get_incident" and data["status"] == "empty":
                    # No further model turn is needed to guess a replacement.
                    # Preserve multi-ID comparisons explicitly requested by the user.
                    named = {i for m in messages if m["role"] == "user"
                             for i in _INCIDENT.findall(m["content"].upper())}
                    tried = {s["filters"]["incident_id"] for s in steps if s["kind"] == "incident_fact"}
                    if not named - tried:
                        return {**update, "outcome": "insufficient_evidence",
                                "reason": "incident_not_found"}
                return update
            except IndexFailure as exc:
                reason = str(exc)
                if reason == "embedding_blocked_credential":
                    reason = "unsafe_payload"
                if reason not in {"time_limit", "token_limit", "budget_exceeded", "tool_limit",
                                  "iteration_limit", "blocked_evidence", "output_limit",
                                  "revision_changed", "unsafe_payload", "evidence_invalid",
                                  "evidence_id_mismatch"}:
                    reason = "tool_failure"
                return {"outcome": "controlled_failure", "reason": reason}
            except Exception:
                return {"outcome": "controlled_failure", "reason": "tool_failure"}

        def route(state: State) -> str:
            """Stop on any disposition, otherwise follow the pending call."""
            if state["outcome"]:
                return after_finish(state)
            if not state["pending"]:
                return "agent"
            return "validate_finish" if state["pending"]["name"] == FINISH_TOOL else "tools"

        def clarification(state: State) -> dict:
            """Pause without side effects. Only this node restarts on Command.resume."""
            reply = interrupt({"need": state["reason"]})
            return {"messages": [*state["messages"],
                                 {"role": "assistant", "content": "Clarify " + state["reason"]},
                                 {"role": "user", "content": reply}],
                    "reason": "", "outcome": None}

        def approval(state: State) -> dict:
            """Interrupt for review without performing side effects on node replay.

            Args:
                state: Checkpointed proposal and investigation history.

            Returns:
                Terminal receipt derived from the host's committed SQLite transaction.
            """
            receipt = interrupt({"review": state["proposed_ticket"]})
            failed = receipt["outcome"] == "ticket_creation_failed"
            return {"outcome": "controlled_failure" if failed else receipt["outcome"],
                    "reason": "ticket_creation_failed" if failed else "",
                    "history": [*state["history"], *receipt["events"]],
                    "ticket_id": receipt["ticket_id"]}

        def after_finish(state: State) -> str:
            """Review needs no model slot. Clarification requires another decision."""
            if state["outcome"] == "awaiting_approval":
                return "approval"
            if state["outcome"] == "clarification_required" and state["iterations"] < limits.iterations:
                return "clarification"
            return END

        def tracked(node: Callable[[State], dict]) -> Callable[[State], dict]:
            """Checkpoint cumulative resource counters alongside each safe update."""
            def step(state: State) -> dict:
                """Exclude user wait time by persisting elapsed active time only."""
                before = len(allowance.events)
                prior = len(allowance.reservations)
                start = time.monotonic()
                update = node(state)
                duration = round(1000 * (time.monotonic() - start), 2)
                for attempt, reserve in zip(allowance.events[before:],
                                            allowance.reservations[prior:]):
                    events.append({"event": "model", "status": attempt.outcome,
                                   "duration_ms": attempt.latency_ms,
                                   "input_tokens": attempt.input_tokens,
                                   "output_tokens": attempt.output_tokens,
                                   "reserved_usd": reserve,
                                   "actual_usd": None if attempt.estimated else attempt.cost})
                if node is decide and update.get("outcome") == "clarification_required":
                    events.append({"event": "validation", "status": "clarification_required",
                                   "diagnostic": "incident_id_required"})
                if node is decide and update.get("pending"):
                    events.append({"event": "selected", "tool": update["pending"]["name"]})
                if node is execute:
                    status = update["steps"][-1]["result"]["status"] if "steps" in update else "failed"
                    events.append({"event": "tool", "tool": state["pending"]["name"],
                                   "duration_ms": duration, "status": status,
                                   "diagnostic": update.get("reason", "")})
                if node is validate_finish:
                    events.append({"event": "validation", "status": update["outcome"],
                                   "diagnostic": update["reason"], "duration_ms": duration})
                    if update.get("proposed_ticket"):
                        events.append({"event": "review", "status": "proposed"})
                # Copy the sequence so later nodes cannot mutate older checkpoints.
                return {**update, "trace_id": trace_id, "trace_events": list(events),
                        "tokens_left": allowance.remaining,
                        "active_seconds": elapsed_before + time.monotonic() - started,
                        "attempts": [asdict(event) for event in allowance.events]}
            return step

        failure_code = "checkpoint_failure"
        with tracing_context(enabled=False), checkpoint_store(directory) as saver:
            graph = StateGraph(State)
            graph.add_node("agent", tracked(decide))
            graph.add_node("tools", tracked(execute))
            graph.add_node("validate_finish", tracked(validate_finish))
            graph.add_node("clarification", tracked(clarification))
            graph.add_node("approval", tracked(approval))
            graph.add_edge("approval", END)
            graph.add_conditional_edges("validate_finish", after_finish, ["clarification", "approval", END])
            graph.add_edge("clarification", "agent")
            graph.add_edge(START, "agent")
            graph.add_conditional_edges("agent", route, ["tools", "validate_finish", "clarification", END])
            graph.add_conditional_edges("tools", route, ["agent", END])
            compiled = graph.compile(checkpointer=saver)
            config = {"configurable": {"thread_id": thread_id}}
            invocation = initial
            if token is not None:
                paused = compiled.get_state(config)
                expected = "approval" if review is not None else "clarification"
                if paused.next != (expected,) or len(paused.interrupts) != 1:
                    return finish(initial, "invalid_resume")
                checkpoint = paused.config["configurable"]["checkpoint_id"]
                state = paused.values
                limits = Limits(**state["settings"])
                mode = state["mode"]
                restored = [Usage(**event) for event in state["attempts"]]
                if review is not None:
                    proposal = state.get("proposed_ticket")
                    if (state["outcome"] != "awaiting_approval" or not proposal
                            or canonical(proposal) != reviewed):
                        return finish(initial, "invalid_review")
                    # The database receipt is authoritative even if the process
                    # stops before LangGraph can save the final projection.
                    receipt = record_review(saver, thread_id, checkpoint, token, proposal, decision)
                    if receipt is None:
                        return finish(initial, "invalid_resume")
                    last_safe = {**state, "ticket_id": receipt["ticket_id"],
                                 "history": [*state["history"], *receipt["events"]]}
                    invocation = Command(resume=receipt)
                else:
                    if not consume_claim(saver, thread_id, checkpoint, token):
                        return finish(initial, "invalid_resume")
                    invocation = Command(resume=text)
                    last_safe = state
                # Restore private history only after consuming the matching claim.
                trace_id = state.get("trace_id", trace_id)
                events.extend(state.get("trace_events", []))
                events.extend([{"event": "checkpoint", "status": "paused"},
                               {"event": "checkpoint", "status": "resumed"}])
                if review is not None:
                    events.extend({"event": "review", "status": code} for code in receipt["events"])
                elapsed_before = state["active_seconds"]
                allowance = Allowance(started + limits.seconds - elapsed_before, state["tokens_left"],
                                      restored)
            if review is None:
                registry = {t.name: t for t in build_tools(index=db, authorised_synthetic=True, mode=mode)}
            config["recursion_limit"] = 2 * limits.iterations + 4
            final = compiled.invoke(invocation, config, durability="sync")
            last_safe = final
            if final["outcome"] in ("clarification_required", "awaiting_approval"):
                pause = compiled.get_state(config)
                expected = "approval" if final["outcome"] == "awaiting_approval" else "clarification"
                if pause.interrupts and pause.next == (expected,):
                    next_token = issue_claim(saver, thread_id, pause.config["configurable"]["checkpoint_id"],
                                             final.get("proposed_ticket"))
            events.append({"event": "checkpoint", "status": "paused" if next_token else "saved"})
            return finish(final)
    except Exception:
        next_token = None
        return finish(last_safe, failure_code)
