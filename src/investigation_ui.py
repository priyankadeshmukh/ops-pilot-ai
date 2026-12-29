"""Present one synthetic investigation per Streamlit session with explicit actions."""

import json
from typing import Literal

import streamlit as st

_EXAMPLES = (
    "What is the status of INC-2026-0001?",
    "How many Ember Vault incidents are in the snapshot?",
    "Escalate INC-2026-0200 for human review.",
)
_NEEDS = {"incident": "Which synthetic incident ID should I investigate?",
          "service": "Which service should I investigate?",
          "symptoms": "What symptoms or error codes did you observe?"}
_LABELS = {"incident_fact": "Incident record", "computed_analytics": "Snapshot analytics",
           "historical_similarity": "Similar incidents", "knowledge": "Knowledge references"}


def _action(sequence: int, action: Literal["submit", "approve", "reject", "reset"]) -> None:
    """Consume one current widget event before invoking the trusted graph host.

    Args:
        sequence: Session-local widget generation. Stale clicks are ignored.
        action: Explicit button choice. Only submit can incur API charges.

    Provider and storage errors leave a fixed message. Never retry automatically
    because a charge or ticket transaction may already have succeeded.
    """
    state = st.session_state
    if sequence != state.get("_inv_sequence", 0):
        return
    prior = state.get("_inv_result")
    phase = prior["outcome"] if prior else None
    if action == "submit":
        if phase not in (None, "clarification_required") or not state.get(f"inv_consent_{sequence}"):
            return
        question = state.get(f"inv_input_{sequence}", "")
        if not question.strip():
            state["_inv_empty"] = True
            return
    elif action != "reset" and phase != "awaiting_approval":
        return

    # Retire the controls first. Never use a token in widget keys, callbacks'
    # arguments, query parameters, shared caches or browser-visible output.
    state["_inv_sequence"] = sequence + 1
    state.pop("_inv_empty", None)
    state.pop("_inv_result", None)
    token = state.pop("_inv_capability", None)
    state.pop("_inv_failed", None)
    if action == "reset":
        return
    state["_inv_failed"] = True
    try:
        from src.investigation import decide_escalation, investigate, resume_investigation

        if action == "submit" and prior is None:
            result = investigate(question, authorised_synthetic=True)
        elif action == "submit":
            result = resume_investigation(prior["thread_id"], question, resume_token=token,
                                          authorised_synthetic=True)
        else:
            result = decide_escalation(prior["thread_id"], decision=action,
                                       ticket=prior["proposed_ticket"], resume_token=token)
        # Store only the host fields needed for display and continuation.
        state["_inv_result"] = {key: result[key] for key in (
            "thread_id", "outcome", "reason", "evidence_status", "steps", "trace",
            "proposed_ticket", "ticket_id")}
        if result.get("resume_token"):
            state["_inv_capability"] = result["resume_token"]
        state["_inv_failed"] = False
    except Exception:
        state.pop("_inv_result", None)
        state.pop("_inv_capability", None)


def _findings(steps: list[dict]) -> None:
    """Show validated tool projections as literal text.

    Args:
        steps: Public results without private transcripts or knowledge procedures.
    """
    if steps:
        st.subheader("Findings")
    for step in steps:
        data = step["result"]
        kind = step["kind"]
        st.markdown(f"**{_LABELS[kind]}**")
        st.text(f"{data['source']} · {data.get('snapshot') or data.get('revision')}")
        if step.get("filters"):
            st.text("Filters · " + json.dumps(step["filters"], ensure_ascii=False))
        if data["status"] == "empty":
            st.info("No matching records.")
        elif kind == "knowledge":
            health = data["freshness"]
            st.text(f"Last scan at retrieval · {health.get('last_successful_scan') or 'Unknown'}"
                    f" · Stale: {health.get('stale')}")
            if data["flags"]:
                st.text("Evidence flags · " + ", ".join(data["flags"]))
            for hit in data["items"]:
                meta = hit["metadata"]
                st.text(f"{hit['citation']} · {hit['evidence_id']} · {meta.get('section_status', '')}"
                        f"\n{meta.get('source_path', '')}")
        elif kind == "computed_analytics":
            metrics = data["metrics"]
            kpis = metrics["kpis"]
            st.text(f"{kpis['total']} total · {kpis['open']} open · {kpis['in_progress']} in progress"
                    f" · {kpis['resolved']} resolved · {data['evidence_id']}")
            with st.expander("All computed metrics"):
                st.text(json.dumps(metrics, indent=2, ensure_ascii=False))
        else:
            if kind == "historical_similarity":
                st.caption("Similar symptoms do not establish a shared root cause.")
            for row in data["items"]:
                st.text(f"{row['incident_id']} · {row['status']} · {row['severity']} · {row['service']}"
                        f"\n{row['title']} · {row['assigned_team']}"
                        f"\nCreated {row['created_at']} · Resolved {row['resolved_at'] or 'unconfirmed'}")


def _activity(trace: dict) -> None:
    """Display the content-free trace, keeping unknown billing distinct.

    Args:
        trace: The host's safe projection across authorised segments.
    """
    with st.expander("Investigation trace"):
        st.text(f"Trace {trace['trace_id']} · {trace['active_ms'] / 1000:.2f} s active"
                f" · {trace['model_requests']} model requests · {trace['embedding_requests']} embeddings")
        st.text(f"Tokens · {trace['input_tokens']} input · {trace['output_tokens']} output"
                f" · {trace['embedding_tokens']} embedding · {trace['reserved_tokens']} reserved")
        if trace["missing_token_reports"]:
            st.caption("Token totals exclude missing provider reports.")
        st.text(f"USD · {trace['reported_usd']:.8f} reported · {trace['estimated_usd']:.8f} estimated"
                f" · {trace['reserved_usd']:.8f} reserved ceiling")
        for event in trace["events"]:
            parts = [event.get(key) for key in ("event", "tool", "status", "diagnostic")]
            if "duration_ms" in event:
                parts.append(f"{event['duration_ms']:.1f} ms")
            st.text(" · ".join(part for part in parts if part))


def _outcome(result: dict, sequence: int) -> None:
    """Present the disposition and any local review independently of findings.

    Args:
        result: Session projection of the validated graph response.
        sequence: Current review controls' single-use generation.
    """
    outcome = result["outcome"]
    if outcome == "completed":
        st.success("Investigation completed. Verify the findings independently.")
    elif outcome == "clarification_required":
        st.info(_NEEDS[result["reason"]])
        if not st.session_state.get("_inv_capability"):
            st.warning("No decision slots remain. Start a new investigation with more detail.")
    elif outcome == "awaiting_approval":
        st.warning("Review this exact proposal. Approval creates one local simulated ticket.")
        st.text(json.dumps(result["proposed_ticket"], ensure_ascii=False, indent=2))
        with st.container(horizontal=True):
            for choice in ("approve", "reject"):
                st.button(choice.title(), key=f"inv_{choice}_{sequence}", on_click=_action,
                          args=(sequence, choice))
    elif outcome == "ticket_created":
        st.success("Simulated ticket created locally.")
    elif outcome == "escalation_rejected":
        st.info("Escalation rejected. No ticket created.")
    elif outcome == "insufficient_evidence":
        st.warning("Insufficient evidence for the requested outcome. No action taken.")
    else:
        st.error("Investigation stopped safely. Check the trace and any local receipt before retrying.")
    if result["ticket_id"]:
        st.text(f"Simulated ticket ID · {result['ticket_id']}")
    if result["evidence_status"] == "tool_evidence_only":
        st.caption("Tool evidence only · These findings do not establish a completed investigation.")
    _findings(result["steps"])
    _activity(result["trace"])


def show_investigation() -> None:
    """Render the synthetic investigation tab without dispatching work on redraw."""
    st.title("Incident Investigation")
    st.caption("Educational prototype · Bundled synthetic incidents only. Verify findings independently. "
               "Escalations are local simulations. No operational systems are changed.")
    state = st.session_state
    sequence = state.get("_inv_sequence", 0)
    result = state.get("_inv_result")
    if result or state.get("_inv_failed"):
        st.button("New investigation", key=f"inv_new_{sequence}", on_click=_action,
                  args=(sequence, "reset"), help="Discard this session view and any pending continuation.")
    if state.get("_inv_failed"):
        st.error("Investigation unavailable. Check local records before trying again.")
        return
    if result:
        _outcome(result, sequence)
        if result["outcome"] != "clarification_required" or not state.get("_inv_capability"):
            return
    else:
        with st.expander("Example questions"):
            for example in _EXAMPLES:
                st.text(example)
    allowed = st.checkbox(
        "I authorise paid OpenRouter requests for this step using synthetic input, history and evidence.",
        key=f"inv_consent_{sequence}")
    st.caption("Never enter credentials, real incident data, CSV records or evaluation answers.")
    with st.form(f"inv_form_{sequence}", enter_to_submit=False):
        st.text_area("Clarification" if result else "Investigation question",
                     key=f"inv_input_{sequence}", max_chars=2000, height=100)
        st.form_submit_button("Continue investigation" if result else "Start investigation",
                              key=f"inv_submit_{sequence}", disabled=not allowed, type="primary",
                              on_click=_action, args=(sequence, "submit"))
    if state.get("_inv_empty"):
        st.warning("Enter a synthetic question or clarification.")
