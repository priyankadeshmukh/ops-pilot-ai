"""Exercise explicit Streamlit investigation events with isolated offline graph fixtures."""

import json
from pathlib import Path
from unittest.mock import Mock

import pytest
from streamlit.testing.v1 import AppTest

from src import investigation
from src.data_loader import load_incidents
from src.investigation_ui import _EXAMPLES
from tests.test_escalation import ESCALATE, _review
from tests.test_investigation_store import ASK, DONE, LOOKUP, Replay, _resume, finish, request_tool


@pytest.fixture
def host(monkeypatch: pytest.MonkeyPatch) -> tuple[Mock, Mock, Mock]:
    """Block every UI graph entry point even when a test unexpectedly submits."""
    start, resume, decide = Mock(), Mock(), Mock()
    monkeypatch.setattr(investigation, "investigate", start)
    monkeypatch.setattr(investigation, "resume_investigation", resume)
    monkeypatch.setattr(investigation, "decide_escalation", decide)
    return start, resume, decide


def _app() -> AppTest:
    """Start the full application with its normal analytics, chat and new tab."""
    app = AppTest.from_file("../app.py", default_timeout=15).run()
    assert not app.exception
    assert [tab.label for tab in app.tabs][:3] == [
        "Incident analytics", "Troubleshooting chat", "Incident Investigation"]
    return app


def _submit(app: AppTest, question: str, sequence: int = 0) -> None:
    """Grant fresh permission, type one synthetic question and submit once."""
    assert app.button(key=f"inv_submit_{sequence}").disabled
    app.checkbox(key=f"inv_consent_{sequence}").check().run()
    app.text_area(key=f"inv_input_{sequence}").set_value(question)
    app.button(key=f"inv_submit_{sequence}").click().run()
    assert not app.exception


def _visible(app: AppTest) -> str:
    """Collect rendered text without serialising session state or hidden capabilities."""
    return "\n".join(str(element.value) for kind in (
        "text", "caption", "markdown", "warning", "success", "info", "error")
        for element in app.get(kind))


def test_startup_and_examples(host: tuple[Mock, Mock, Mock]) -> None:
    """No startup or tab-related event pays for requests, including incomplete uploads."""
    app = _app()
    assert len(app.metric) == 8 and app.button(key="inv_submit_0").disabled
    app.checkbox(key="kb_consent").check().run()
    assert app.button(key="inv_submit_0").disabled
    app.radio[0].set_value("Upload CSV").run()
    assert app.file_uploader and all(q in _visible(app) for q in _EXAMPLES)
    _submit(app, "   ")
    assert not any(call.called for call in host)
    data = load_incidents().set_index("incident_id")
    assert data.loc["INC-2026-0001", "status"] == "Resolved"
    assert data.loc["INC-2026-0200", "status"] == "Open"
    assert "Ember Vault" in set(data["service"])


def test_trace_and_reset(tmp_path: Path, host: tuple[Mock, Mock, Mock]) -> None:
    """Reruns preserve findings and a reset starts another thread without prior context."""
    start, resume, decide = host
    client = Replay(tmp_path)
    initial = client.run(LOOKUP, finish(), question=_EXAMPLES[0])
    second = client.run(finish("insufficient_evidence"))
    start.side_effect = [initial, second]
    app = _app()
    _submit(app, _EXAMPLES[0])
    app.selectbox(key="kb_mode").select("Dense similarity").run()
    app.run()
    start.assert_called_once_with(_EXAMPLES[0], authorised_synthetic=True)
    view = _visible(app)
    for text in ("Investigation completed", "INC-2026-0001 · Resolved", "data/incidents.csv",
                 "tool · get_incident · ok", "2 model requests", "0.00020000 reported",
                 "180 input", initial["trace"]["trace_id"]):
        assert text in view
    assert initial["thread_id"] not in view
    app.button(key="inv_new_1").click().run()
    assert initial["trace"]["trace_id"] not in _visible(app)
    _submit(app, _EXAMPLES[1], 2)
    assert "Insufficient evidence" in _visible(app) and "Resolved" not in _visible(app.tabs[2])
    assert app.session_state["_inv_result"]["thread_id"] != initial["thread_id"]
    assert start.call_count == 2 and not resume.called and not decide.called


def test_clarification(tmp_path: Path, host: tuple[Mock, Mock, Mock]) -> None:
    """Require renewed consent, use the exact host capability and consume it once."""
    start, resume, decide = host
    client = Replay(tmp_path)
    # Replay.run uses the imported graph function independent of UI entry points.
    pause = client.run(LOOKUP, ASK, question="Check INC-2026-0001")
    start.return_value = pause
    resume.return_value = _resume(client, pause, DONE)
    app = _app()
    _submit(app, "Check snapshot symptoms")
    app.run()
    assert "Which service" in _visible(app) and "Tool evidence only" in _visible(app)
    assert not resume.called and not app.checkbox(key="inv_consent_1").value
    assert pause["resume_token"] not in _visible(app)
    assert "resume_token" not in app.session_state["_inv_result"]
    _submit(app, "Ember Vault", 1)
    app.run()
    resume.assert_called_once_with(pause["thread_id"], "Ember Vault",
                                   resume_token=pause["resume_token"], authorised_synthetic=True)
    assert "Investigation completed" in _visible(app) and not decide.called
    assert "_inv_capability" not in app.session_state


@pytest.mark.parametrize("choice", ["approve", "reject"])
def test_review(tmp_path: Path, host: tuple[Mock, Mock, Mock], choice: str) -> None:
    """Render the exact immutable proposal and send one explicit host decision."""
    start, resume, decide = host
    question = _EXAMPLES[2]
    lookup = request_tool("get_incident", {"incident_id": "INC-2026-0200"})
    pause = Replay(tmp_path).run(lookup, ESCALATE, question=question)
    start.return_value = pause
    receipt = _review(tmp_path, pause, choice)
    decide.return_value = receipt
    app = _app()
    _submit(app, question)
    app.run()
    assert not decide.called and pause["resume_token"] not in _visible(app)
    assert any(json.loads(t.value) == pause["proposed_ticket"]
               for t in app.text if t.value.startswith("{"))
    app.button(key=f"inv_{choice}_1").click().run()
    app.run()
    decide.assert_called_once_with(pause["thread_id"], decision=choice,
                                  ticket=pause["proposed_ticket"], resume_token=pause["resume_token"])
    assert not resume.called and start.call_count == 1 and "_inv_capability" not in app.session_state
    assert not any(b.label in ("Approve", "Reject") for b in app.button)
    assert (receipt["ticket_id"] if choice == "approve" else "Escalation rejected") in _visible(app)


def test_failure_and_abandon(tmp_path: Path, host: tuple[Mock, Mock, Mock]) -> None:
    """Abandoning a pause drops the capability and host failures expose no exception text."""
    start, resume, decide = host
    client = Replay(tmp_path)
    pause = client.run(ASK)
    failure = client.run(LOOKUP, 503, question=_EXAMPLES[0])
    start.side_effect = [pause, failure, RuntimeError("private-marker")]
    app = _app()
    _submit(app, "Investigate a service")
    app.button(key="inv_new_1").click().run()
    assert "_inv_capability" not in app.session_state
    _submit(app, _EXAMPLES[0], 2)
    assert "Tool evidence only" in _visible(app) and "http_503" in _visible(app)
    assert "Investigation completed" not in _visible(app)
    app.button(key="inv_new_3").click().run()
    _submit(app, _EXAMPLES[0], 4)
    app.run()
    assert "Investigation unavailable" in _visible(app) and "private-marker" not in _visible(app)
    assert start.call_count == 3 and not resume.called and not decide.called


def test_knowledge_and_analytics(tmp_path: Path, host: tuple[Mock, Mock, Mock]) -> None:
    """Citations and computed metrics render without exposing retrieved procedure text."""
    client = Replay(tmp_path)
    client.db.refresh()
    result = client.run(request_tool("search_knowledge_base", {"query": "QD-IDX-429"}),
                        request_tool("get_incident_analytics", {"service": "Ember Vault"}, "call_2"),
                        finish())
    hit = result["steps"][0]["result"]["items"][0]
    hit["text"] = "private-marker"
    host[0].return_value = result
    app = _app()
    _submit(app, _EXAMPLES[1])
    view = _visible(app)
    assert hit["citation"] in view and hit["evidence_id"] in view and "private-marker" not in view
    assert "Snapshot analytics" in view and "Ember Vault" in view
