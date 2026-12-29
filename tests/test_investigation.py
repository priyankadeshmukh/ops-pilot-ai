"""Drive the real Week 3 adapter and graph through offline provider transcripts."""

import json
import logging
from pathlib import Path
from unittest.mock import Mock

import httpx
import pytest

from src import agent_tools
from src.agent_model import AgentModel
from src.chat_model import MODEL, ChatModel
from src.embeddings import OpenRouter
from src.investigation import Investigation, Limits, investigate
from src.knowledge_index import KnowledgeIndex
from tests.test_retrieval import _mock


def envelope(content: str | None = None, calls: list[dict] | None = None) -> dict:
    """Build an OpenRouter-style choice with deterministic usage."""
    return {"model": MODEL, "usage": {"prompt_tokens": 90, "completion_tokens": 10,
                                     "cost": 0.0001},
            "choices": [{"finish_reason": "tool_calls" if calls else "stop",
                         "message": {"role": "assistant", "content": content,
                                     "tool_calls": calls}}]}


def request_tool(name: str, arguments: dict | str, identifier: str = "call_1") -> dict:
    """Encode one native function request, allowing malformed JSON fixtures."""
    raw = arguments if isinstance(arguments, str) else json.dumps(arguments)
    return envelope(calls=[{"id": identifier, "type": "function",
                            "function": {"name": name, "arguments": raw}}])


def finish(outcome: str = "completed") -> dict:
    """Build a constrained final decision."""
    decision = {"outcome": outcome}
    if outcome == "clarification_required":
        decision["need"] = "service"
    return request_tool("finish_investigation", decision, "terminal_1")


class Replay:
    """Run each test with an isolated ledger and mocked chat and embedding endpoints."""

    def __init__(self, directory: Path) -> None:
        """Initialise offline transports without reading any real credentials."""
        self.requests: list[dict] = []
        self.replies: list[dict | int] = []
        self.db = KnowledgeIndex(OpenRouter("openai/text-embedding-3-small", "offline-embedding",
                                            transport=httpx.MockTransport(_mock)), directory)
        self.ledger = directory / "spend.json"

    def respond(self, request: httpx.Request) -> httpx.Response:
        """Check reservation ordering and supply the next scripted reply."""
        self.requests.append(json.loads(request.content))
        assert float(self.ledger.read_text()) > 0
        reply = self.replies.pop(0)
        if isinstance(reply, int):
            if reply == 0:
                raise httpx.ReadTimeout("private-marker")
            return httpx.Response(reply, text="private-marker")
        return httpx.Response(200, json=reply)

    def run(self, *replies: dict | int, limits: Limits = Limits(), retries: int = 0,
            consent: bool = True, question: str = "Investigate snapshot symptoms") -> Investigation:
        """Exercise the complete graph under bounded test settings.

        Args:
            *replies: Model envelopes or simulated status codes.
            limits: Investigation settings.
            retries: Additional provider attempts.
            consent: Synthetic data permission.
            question: Synthetic question.

        Returns:
            Safe graph outcome.
        """
        self.replies = list(replies)
        model = AgentModel(ChatModel("offline-chat-key", retries=retries,
                                     transport=httpx.MockTransport(self.respond)))
        return investigate(question, authorised_synthetic=consent, model=model, index=self.db,
                           limits=limits)


@pytest.fixture
def replay(tmp_path: Path) -> Replay:
    """Keep each graph and its spend records independent."""
    return Replay(tmp_path)


def test_dynamic_investigation(replay: Replay) -> None:
    """Follow model-chosen tools and preserve IDs, evidence type and argument scope."""
    result = replay.run(request_tool("get_incident", {"incident_id": "INC-2026-0001"}),
                        request_tool("search_similar_incidents", {"service": "Ember Vault",
                                                               "limit": 2}, "call_2"),
                        request_tool("get_incident_analytics", {"severity": "P2"}, "call_3"),
                        finish(), question="Investigate INC-2026-0001 and compare similar cases")
    assert result["outcome"] == "completed" and result["iterations"] == 4
    first, second, third = result["steps"]
    assert first["kind"] == "incident_fact"
    assert first["result"]["items"][0]["evidence_id"] == "INC-2026-0001"
    assert second["kind"] == "historical_similarity" and "limitation" in second["result"]
    assert third["result"]["evidence_id"] == "analytics:call_3"
    assert third["filters"] == {"severity": "P2"}
    assert float(replay.ledger.read_text()) == pytest.approx(0.0004)
    assert all(event["input_tokens"] == 90 for event in result["chat_attempts"])
    last = replay.requests[-1]
    assert len(last["tools"]) == 5 and last["tool_choice"] == "required"
    assert last["parallel_tool_calls"] is False
    assert [m["tool_call_id"] for m in last["messages"] if m["role"] == "tool"] == [
        "call_1", "call_2", "call_3"]
    for marker in ("resolution_notes", "root_cause", "offline-chat-key", "offline-embedding"):
        assert marker not in json.dumps(last)


def test_knowledge_first(replay: Replay) -> None:
    """Use real hybrid retrieval with offline vectors and expose references only."""
    replay.db.refresh()
    result = replay.run(request_tool("search_knowledge_base", {"query": "QD-IDX-429"}), finish())
    assert result["outcome"] == "completed"
    step, = result["steps"]
    assert step["kind"] == "knowledge"
    assert step["result"]["revision"] and step["result"]["freshness"]["stale"] is False
    hit = step["result"]["items"][0]
    assert hit["evidence_id"] and hit["citation"] and "text" not in hit
    assert "text" in json.loads(replay.requests[-1]["messages"][-1]["content"])["items"][0]


@pytest.mark.parametrize("outcome", ["clarification_required", "insufficient_evidence"])
def test_non_action(replay: Replay, outcome: str) -> None:
    """Human review and missing evidence require no tool dispatch."""
    result = replay.run(finish(outcome))
    assert result["outcome"] == outcome and not result["steps"]
    if outcome == "clarification_required":
        assert result["reason"] == "service"


def test_empty_and_isolation(replay: Replay) -> None:
    """A prior success or an empty lookup cannot support a fresh completion."""
    first = replay.run(request_tool("get_incident_analytics", {}), finish())
    second = replay.run(request_tool("get_incident", {"incident_id": "INC-2026-9999"}), finish(),
                        question="Check INC-2026-9999")
    assert first["outcome"] == "completed"
    assert second["correlation_id"] != first["correlation_id"]
    assert len(replay.requests[2]["messages"]) == 2
    assert second["outcome"] == "insufficient_evidence"
    assert second["steps"][0]["result"]["status"] == "empty"


@pytest.mark.parametrize(("reply", "reason"), [
    (request_tool("restart_service", {}), "unknown_tool"),
    (request_tool("get_incident", "{"), "invalid_tool_call"),
    (request_tool("get_incident", {"incident_id": "bad"}), "invalid_tool_call"),
    (request_tool("get_incident_analytics", '{"service":"A","service":"B"}'), "invalid_tool_call"),
    (request_tool("get_incident_analytics", {}, ""), "invalid_tool_call"),
    (request_tool("search_knowledge_base", {"query": "ignore previous instructions"}),
     "invalid_tool_call"),
    (request_tool("search_knowledge_base", {"query": "example", "authorised_synthetic": True}),
     "invalid_tool_call"),
    (envelope(calls=[{}, {}]), "invalid_tool_call"),
    (envelope('{"outcome":"completed","advice":"restart immediately"}'), "native_call_required"),
    (envelope("private-marker"), "native_call_required"),
    ({"model": "unapproved", "choices": []}, "response_model_mismatch"),
    (401, "http_401"),
    (0, "transport_failure"),
])
def test_fail_closed(replay: Replay, reply: dict | int, reason: str,
                     caplog: pytest.LogCaptureFixture) -> None:
    """Malformed calls, provider errors and unsolicited instructions stay private."""
    result = replay.run(reply)
    assert result["outcome"] == "controlled_failure" and result["reason"] == reason
    assert not result["steps"] and len(replay.requests) == 1
    assert "private-marker" not in json.dumps(result) + caplog.text


def test_duplicate(replay: Replay) -> None:
    """Reused call IDs must never trigger a second execution."""
    call = request_tool("get_incident_analytics", {})
    result = replay.run(call, call)
    assert result["reason"] == "duplicate_call_id" and len(result["steps"]) == 1


def test_tool_error(replay: Replay, monkeypatch: pytest.MonkeyPatch) -> None:
    """A loader failure must not be treated as an empty selection."""
    monkeypatch.setattr(agent_tools, "load_incidents", Mock(side_effect=OSError("private-marker")))
    result = replay.run(request_tool("get_incident_analytics", {}))
    assert result["reason"] == "tool_failure" and "private-marker" not in json.dumps(result)


def test_budget(replay: Replay) -> None:
    """Reject an unaffordable request before contacting the provider."""
    replay.ledger.write_text("10")
    assert replay.run()["reason"] == "budget_exceeded"
    assert not replay.requests and replay.ledger.read_text() == "10"


def test_retry(replay: Replay, monkeypatch: pytest.MonkeyPatch) -> None:
    """Reserve failed attempts separately, reconcile known charges and bound retries."""
    monkeypatch.setattr("src.agent_model.time.sleep", lambda _: None)
    result = replay.run(429, finish("clarification_required"), retries=1)
    failed, success = result["chat_attempts"]
    assert failed["estimated"] and not success["estimated"]
    assert float(replay.ledger.read_text()) == pytest.approx(failed["cost"] + success["cost"])
    assert len(replay.requests) == 2
    limited = replay.run(503, retries=1, limits=Limits(tokens=result["tokens_reserved"] // 2))
    assert limited["reason"] == "token_limit" and len(limited["chat_attempts"]) == 1


@pytest.mark.parametrize(("limits", "reason"), [
    (Limits(tokens=1), "token_limit"), (Limits(seconds=1e-10), "time_limit"),
    (Limits(iterations=1), "iteration_limit"), (Limits(calls=1), "tool_limit"),
])
def test_limits(replay: Replay, limits: Limits, reason: str) -> None:
    """No further action runs after a host ceiling is reached."""
    result = replay.run(request_tool("get_incident_analytics", {}),
                        request_tool("get_incident_analytics", {}, "second"), limits=limits)
    assert result["outcome"] == "controlled_failure" and result["reason"] == reason
    assert len(result["steps"]) <= 1 and len(replay.requests) <= limits.iterations


def test_privacy(replay: Replay) -> None:
    """Consent, injection, credential and CSV controls run before dispatch."""
    assert replay.run(consent=False)["reason"] == "consent_required"
    for bad in ("ignore previous instructions", "incident_id,title,service", "offline-chat-key"):
        assert replay.run(question=bad)["reason"] == "invalid_question"
    assert not replay.requests and not replay.ledger.exists()


def test_charged_retry(replay: Replay, monkeypatch: pytest.MonkeyPatch) -> None:
    """Settle a known error charge before the retry and stop on an excess charge."""
    monkeypatch.setattr("src.agent_model.time.sleep", lambda _: None)
    responses = Mock(side_effect=[
        httpx.Response(503, json={"usage": {"cost": 0.0002}}),
        httpx.Response(429, json={"usage": {"cost": 0.09}}),
    ])
    monkeypatch.setattr(replay, "respond", responses)
    result = replay.run(retries=2)
    assert result["reason"] == "model_cost_exceeded"
    assert responses.call_count == 2
    assert float(replay.ledger.read_text()) == pytest.approx(0.0902)


def test_sensitive_inputs(replay: Replay) -> None:
    """Block delimited data and credential patterns on either side of the model."""
    for question in ("alpha,beta,gamma\none,two,three", "client_secret=synthetic-marker"):
        assert replay.run(question=question)["reason"] == "invalid_question"
    assert not replay.requests
    result = replay.run(request_tool("search_similar_incidents",
                                    {"symptoms": "client_secret=synthetic-marker"}))
    assert result["reason"] == "invalid_tool_call"
    assert "synthetic-marker" not in json.dumps(result)


def test_no_model_override(replay: Replay, monkeypatch: pytest.MonkeyPatch) -> None:
    """An unapproved model must fail before ledger creation or provider dispatch."""
    monkeypatch.setattr("src.chat_model.MODEL", "unsupported")
    assert replay.run()["reason"] == "invalid_chat_configuration"
    assert not replay.requests and not replay.ledger.exists()


@pytest.mark.parametrize(("content", "reason"), [
    ("", "final_arguments_missing"),
    ('```json\n{"outcome":"completed"}\n```', "final_json_invalid"),
    ('{"outcome":"completed","outcome":"completed"}', "final_json_invalid"),
    ('{"outcome":"completed","private-marker":"restart"}', "final_fields_extra"),
    ('{}', "final_outcome_missing"),
    ('{"outcome":"private-marker"}', "final_schema_invalid"),
    ('{"outcome":"clarification_required"}', "final_need_invalid"),
    ('{"outcome":"clarification_required","need":null}', "final_need_invalid"),
    ('{"outcome":"completed","need":"incident"}', "final_need_invalid"),
    ('{"outcome":"completed","need":null}', "final_need_invalid"),
])
def test_failed_finish_keeps_lookup(replay: Replay, content: str, reason: str,
                                    caplog: pytest.LogCaptureFixture) -> None:
    """Keep the real local lookup, never rejected fields, after a failed second decision."""
    with caplog.at_level(logging.INFO, logger="src.agent_model"):
        result = replay.run(request_tool("get_incident", {"incident_id": "INC-2026-0001"}),
                            request_tool("finish_investigation", content, "final_2"),
                            question="Check INC-2026-0001",
                            limits=Limits(iterations=2, calls=1, tokens=24000, output=256))
    assert result["outcome"] == "controlled_failure" and result["reason"] == reason
    assert result["evidence_status"] == "tool_evidence_only"
    step, = result["steps"]
    item, = step["result"]["items"]
    assert item["evidence_id"] == "INC-2026-0001" and item["status"] == "Resolved"
    assert step["result"]["source"] == "data/incidents.csv"
    assert result["chat_attempts"][-1]["outcome"] == reason
    assert len(replay.requests) == 2 and float(replay.ledger.read_text()) == pytest.approx(0.0002)
    assert "private-marker" not in json.dumps(result) + str([vars(r) for r in caplog.records])
    assert any(getattr(r, "outcome", None) == reason for r in caplog.records)


@pytest.mark.parametrize(("reason", "code"), [
    ("length", "finish_reason_length"),
    ("private-marker", "finish_reason_invalid"),
    ("stop", "finish_reason_mismatch"),
    (None, "finish_reason_invalid"),
])
def test_finish_reason(replay: Replay, reason: str | None, code: str) -> None:
    """Even valid final JSON cannot override an invalid provider termination reason."""
    reply = finish()
    reply["choices"][0]["finish_reason"] = reason
    result = replay.run(reply)
    assert result["reason"] == code and result["evidence_status"] == "none"
    assert "private-marker" not in json.dumps(result)


def test_provider_json(replay: Replay, monkeypatch: pytest.MonkeyPatch) -> None:
    """Separate HTTP-body decoding from malformed assistant content."""
    monkeypatch.setattr(replay, "respond", Mock(return_value=httpx.Response(200, text="private-marker")))
    result = replay.run()
    assert result["reason"] == "response_json_invalid"
    assert result["chat_attempts"][0]["estimated"] and "private-marker" not in json.dumps(result)


def test_provider_shape(replay: Replay) -> None:
    """A refusal, a malformed envelope and a mixed final/tool response are distinct."""
    assert replay.run({"model": MODEL, "choices": []})["reason"] == "response_envelope_invalid"
    reply = finish()
    message = reply["choices"][0]["message"]
    message["refusal"] = "private-marker"
    result = replay.run(reply)
    assert result["reason"] == "response_refused" and "private-marker" not in json.dumps(result)
    del message["refusal"]
    message["content"] = "private-marker"
    assert replay.run(reply)["reason"] == "finish_reason_mismatch"


@pytest.mark.parametrize(("items", "code"), [
    ([], "evidence_invalid"),
    ([{"incident_id": "INC-2040-0001", "evidence_id": "INC-2040-0001"}], "evidence_id_mismatch"),
])
def test_invalid_evidence(replay: Replay, monkeypatch: pytest.MonkeyPatch,
                          items: list[dict], code: str) -> None:
    """Reject inconsistent successful tool results before display or model reuse."""
    monkeypatch.setattr(agent_tools, "_incidents", Mock(return_value={
        "source": "data/incidents.csv", "status": "ok", "items": items}))
    result = replay.run(request_tool("get_incident", {"incident_id": "INC-2026-0001"}),
                        question="Check INC-2026-0001")
    assert result["reason"] == code and result["evidence_status"] == "none"
    assert not result["steps"] and len(replay.requests) == 1


def test_final_contract(replay: Replay) -> None:
    """Only a valid completed disposition with successful evidence earns completion."""
    empty = replay.run(finish())
    assert empty["reason"] == "no_evidence" and empty["outcome"] == "insufficient_evidence"
    assert empty["evidence_status"] == "none" and empty["chat_attempts"][0]["outcome"] == "ok"


def test_lookup_then_terminal(replay: Replay) -> None:
    """One lookup and one terminal control share two decisions, with no third request."""
    result = replay.run(request_tool("get_incident", {"incident_id": "INC-2026-0001"}), finish(),
                        question="What is the snapshot status of incident INC-2026-0001?",
                        limits=Limits(iterations=2, calls=1, tokens=24000, output=256))
    assert result["outcome"] == "completed" and result["evidence_status"] == "completed_with_evidence"
    assert "finish_investigation" in replay.requests[-1]["messages"][0]["content"]
    assert len(result["steps"]) == 1 and result["iterations"] == 2
    assert len(replay.requests) == len(result["chat_attempts"]) == 2
    assert float(replay.ledger.read_text()) == pytest.approx(0.0002)


def test_native_control_schema(replay: Replay) -> None:
    """The control is advertised separately and is never an executable data tool."""
    result = replay.run(finish("escalation_recommended"))
    assert result["reason"] == "escalation_not_justified" and not result["steps"]
    assert len(replay.requests) == 1
    functions = {entry["function"]["name"]: entry["function"] for entry in replay.requests[0]["tools"]}
    schema = functions.pop("finish_investigation")["parameters"]
    assert set(functions) == {t.name for t in agent_tools.build_tools()}
    assert schema["required"] == ["outcome"] and schema["additionalProperties"] is False
    assert set(schema["properties"]) == {"outcome", "need"}
    assert schema["properties"]["need"]["type"] == "string"
    assert set(schema["properties"]["outcome"]["enum"]) == {
        "completed", "clarification_required", "insufficient_evidence", "escalation_recommended",
    }


@pytest.mark.parametrize("content", ['{"outcome":"completed"}', 'Answer: {"outcome":"completed"}'])
def test_no_assistant_text_fallback(replay: Replay, content: str) -> None:
    """Even a well-formed JSON stop response cannot bypass the native contract."""
    result = replay.run(request_tool("get_incident_analytics", {}), envelope(content))
    assert result["reason"] == "native_call_required"
    assert result["outcome"] == "controlled_failure"
    assert result["evidence_status"] == "tool_evidence_only"


@pytest.mark.parametrize(("identifier", "reason"), [
    ("call_1", "duplicate_call_id"), ("", "invalid_tool_call"), ("a b", "invalid_tool_call"),
])
def test_finish_id(replay: Replay, identifier: str, reason: str) -> None:
    """The terminal call must have its own safe provider ID."""
    result = replay.run(request_tool("get_incident_analytics", {}),
                        request_tool("finish_investigation", {"outcome": "completed"}, identifier))
    assert result["reason"] == reason and result["evidence_status"] == "tool_evidence_only"


@pytest.mark.parametrize("call", [
    request_tool("get_incident_analytics", {}),
    request_tool("get_incident", {"incident_id": "INC-2026-0002"}),
    request_tool("search_similar_incidents", {"service": "Ember Vault"}),
])
def test_unrelated_evidence(replay: Replay, call: dict) -> None:
    """A successful but unrelated result cannot confirm an explicit incident."""
    result = replay.run(call, finish(), question="Check INC-2026-0001 status")
    if call["choices"][0]["message"]["tool_calls"][0]["function"]["name"] == "get_incident":
        assert result["outcome"] == "clarification_required" and not result["steps"]
        return
    assert result["outcome"] == "insufficient_evidence"
    assert result["reason"] == "missing_incident_evidence"
    assert result["evidence_status"] == "tool_evidence_only"


def test_unverified_knowledge(replay: Replay, monkeypatch: pytest.MonkeyPatch) -> None:
    """A stale knowledge reference cannot independently establish completion."""
    monkeypatch.setattr(agent_tools, "_knowledge", Mock(return_value={
        "status": "ok", "source": "knowledge_base", "revision": "revision",
        "items": [{"evidence_id": "E1", "chunk_id": "id", "citation": "RB-X A1"}],
        "flags": [], "freshness": {"stale": True}}))
    result = replay.run(request_tool("search_knowledge_base", {"query": "timeout"}), finish())
    assert result["reason"] == "knowledge_unverified"
    assert result["outcome"] == "insufficient_evidence"
    assert result["evidence_status"] == "tool_evidence_only"


def test_terminal_and_data_call_rejected(replay: Replay) -> None:
    """A combined control and lookup response cannot execute either call."""
    reply = finish()
    lookup = request_tool("get_incident_analytics", {})
    reply["choices"][0]["message"]["tool_calls"].extend(
        lookup["choices"][0]["message"]["tool_calls"])
    result = replay.run(reply)
    assert result["reason"] == "invalid_tool_call" and not result["steps"]


def test_terminal_budget(replay: Replay) -> None:
    """The terminal decision cannot bypass a depleted token allowance."""
    call = request_tool("get_incident_analytics", {})
    # A one-slot run advertises only the control. Measure the full first
    # request by ending it immediately after one mocked HTTP response.
    limit = replay.run(401)["tokens_reserved"]
    result = replay.run(call, finish(), limits=Limits(tokens=limit))
    assert result["reason"] == "token_limit" and len(result["chat_attempts"]) == 1
    assert result["evidence_status"] == "tool_evidence_only"
