"""Exercise host-only escalation decisions against isolated real SQLite stores."""

import json
import sqlite3
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from copy import deepcopy
from pathlib import Path

import pytest
from langgraph.checkpoint.sqlite import SqliteSaver

from src.escalation import Decision
from src.investigation import Investigation, Limits, decide_escalation
from src.investigation_store import checkpoint_store
from tests.test_investigation_store import ASK, LOOKUP, Replay, _resume, finish, request_tool

ESCALATE = finish("escalation_recommended")


def _review(path: Path, pause: Investigation, decision: Decision = "approve") -> Investigation:
    """Return a local human decision receipt without instantiating a provider."""
    return decide_escalation(pause["thread_id"], decision=decision,
                             ticket=pause["proposed_ticket"], resume_token=pause["resume_token"],
                             directory=path)


def _rows(path: Path) -> list[tuple]:
    """Read only the simulated ticket table in the test store."""
    with closing(sqlite3.connect(path / "investigations.sqlite")) as conn:
        return conn.execute("SELECT thread,ticket_id,payload FROM simulated_tickets").fetchall()


@pytest.fixture
def pause(tmp_path: Path) -> Investigation:
    """Use both model slots before the host receives a real approval interrupt."""
    return Replay(tmp_path).run(LOOKUP, ESCALATE, limits=Limits(iterations=2, calls=1),
                                question="Escalate INC-2026-0001")


def test_approve_once(tmp_path: Path, pause: Investigation, monkeypatch: pytest.MonkeyPatch) -> None:
    """Validate exact evidence, ticket history, no model calls and replay refusal."""
    assert pause["outcome"] == "awaiting_approval" and pause["history"] == ["proposed"]
    assert pause["resume_token"] and not _rows(tmp_path)
    ticket = pause["proposed_ticket"]
    assert ticket["investigation_id"] == pause["thread_id"]
    assert ticket["incident_id"] == "INC-2026-0001" and ticket["service"] == "Ember Vault"
    assert ticket["severity"] == "P3" and ticket["evidence"][0]["status"] == "Resolved"
    assert "root_cause" not in ticket and "description" not in ticket
    ledger = tmp_path / "spend.json"
    before = ledger.read_bytes()

    def forbidden(*args: object, **kwargs: object) -> None:
        """No model or read-only tool registry should be needed for review."""
        pytest.fail("Unexpected provider or tool access")

    monkeypatch.setattr("src.investigation.AgentModel", forbidden)
    monkeypatch.setattr("src.investigation.build_tools", forbidden)
    result = _review(tmp_path, pause)
    assert result["outcome"] == "ticket_created" and result["ticket_id"].startswith("SIM-")
    assert result["history"] == ["proposed", "approved", "ticket_created"]
    assert result["chat_attempts"] == pause["chat_attempts"] and result["steps"] == pause["steps"]
    assert ledger.read_bytes() == before and result["resume_token"] is None
    for choice in ("approve", "reject"):
        assert _review(tmp_path, pause, choice)["reason"] == "invalid_resume"
    (thread, ticket_id, payload), = _rows(tmp_path)
    assert thread == pause["thread_id"] and ticket_id == result["ticket_id"]
    assert json.loads(payload) == ticket
    with checkpoint_store(tmp_path) as saver:
        state = saver.get({"configurable": {"thread_id": thread}})["channel_values"]
        assert state["history"] == result["history"] and state["ticket_id"] == ticket_id
    assert pause["resume_token"].encode() not in (tmp_path / "investigations.sqlite").read_bytes()


def test_reject(tmp_path: Path, pause: Investigation) -> None:
    """A durable rejection cannot be reversed by replaying an approval."""
    result = _review(tmp_path, pause, "reject")
    assert result["outcome"] == "escalation_rejected"
    assert result["history"] == ["proposed", "rejected"] and result["ticket_id"] is None
    assert result["steps"] == pause["steps"]
    assert _review(tmp_path, pause)["reason"] == "invalid_resume"
    assert not _rows(tmp_path)


def test_restart(tmp_path: Path, pause: Investigation) -> None:
    """Reopen the graph in another Python process, passing the capability privately."""
    script = """
import sys, json
from pathlib import Path
from src.investigation import decide_escalation
thread, token, proposal = json.load(sys.stdin)
receipt = decide_escalation(thread, decision="approve", ticket=proposal, resume_token=token,
                            directory=Path(sys.argv[1]))
sys.stdout.write(receipt["outcome"])
"""
    raw = json.dumps([pause["thread_id"], pause["resume_token"], pause["proposed_ticket"]])
    result = subprocess.run([sys.executable, "-B", "-c", script, str(tmp_path)], text=True,
                            input=raw, capture_output=True, timeout=60, check=True)
    assert result.stdout == "ticket_created" and len(_rows(tmp_path)) == 1


@pytest.mark.parametrize("field", ["severity", "investigation_id", "reason", "incident_id",
                                   "service", "evidence", "extra"])
def test_tamper(tmp_path: Path, pause: Investigation, field: str) -> None:
    """Every field including nested evidence must match the checkpoint exactly."""
    altered = deepcopy(pause)
    ticket = altered["proposed_ticket"]
    if field == "evidence":
        ticket[field][0]["status"] = "Open"
    else:
        ticket[field] = "private-marker"
    result = _review(tmp_path, altered)
    assert result["reason"] == "invalid_review" and not _rows(tmp_path)
    assert "private-marker" not in json.dumps(result)
    assert _review(tmp_path, pause, "reject")["outcome"] == "escalation_rejected"


def test_host_only(tmp_path: Path, pause: Investigation) -> None:
    """No model write definition exists and ambiguous host inputs cannot approve."""
    client = Replay(tmp_path)
    for name in ("approve_ticket", "decide_escalation", "create_ticket"):
        assert client.run(request_tool(name, {}))["reason"] == "unknown_tool"
    assert len(client.requests[0]["tools"]) == 5
    assert client.run(request_tool("finish_investigation", {
        "outcome": "escalation_recommended", "approve": True}))["reason"] == "final_fields_extra"
    for choice in (True, None, "yes", "APPROVE"):
        assert _review(tmp_path, pause, choice)["reason"] == "invalid_review"
    for token in ("", None, "0" * 64):
        assert _review(tmp_path, {**pause, "resume_token": token})["outcome"] == "controlled_failure"
    assert not _rows(tmp_path)


def test_thread_and_pause_isolation(tmp_path: Path, pause: Investigation) -> None:
    """Prevent crossing investigations or consuming an approval as clarification."""
    client = Replay(tmp_path)
    other = client.run(LOOKUP, ESCALATE, question="Escalate INC-2026-0001")
    wrong = {**other, "resume_token": pause["resume_token"]}
    denied = _review(tmp_path, wrong)
    assert denied["reason"] == "invalid_resume" and not denied["steps"]
    assert _resume(client, pause, text="approve")["reason"] == "invalid_resume"
    clarification = client.run(ASK)
    assert _review(tmp_path, {**clarification, "proposed_ticket": pause["proposed_ticket"]})[
        "reason"] == "invalid_resume"
    assert not _rows(tmp_path)
    assert _review(tmp_path, pause)["outcome"] == "ticket_created"
    assert _review(tmp_path, other, "reject")["outcome"] == "escalation_rejected"


def test_competing_approvals(tmp_path: Path, pause: Investigation) -> None:
    """Two simultaneous hosts cannot create two tickets."""
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: _review(tmp_path, pause), range(2)))
    assert sorted(r["outcome"] for r in results) == ["controlled_failure", "ticket_created"]
    assert len(_rows(tmp_path)) == 1


def test_service_proposal(tmp_path: Path) -> None:
    """Single-service totals can support review without inventing incident severity."""
    result = Replay(tmp_path).run(request_tool("get_incident_analytics", {"service": "Ember Vault"}),
                                  ESCALATE, question="Escalate Ember Vault")
    proposal = result["proposed_ticket"]
    assert proposal["incident_id"] is None and proposal["severity"] == "unknown"
    assert proposal["evidence"][0]["total"] == result["steps"][0]["result"]["metrics"]["kpis"]["total"]
    assert _review(tmp_path, result)["outcome"] == "ticket_created"


def test_unrelated_evidence(tmp_path: Path) -> None:
    """Unrelated incidents and symptom matches alone cannot issue a ticket claim."""
    for call in (LOOKUP, request_tool("search_similar_incidents", {"service": "Ember Vault"})):
        result = Replay(tmp_path).run(call, ESCALATE, question="Escalate INC-2026-0002")
        if call == LOOKUP:
            assert result["outcome"] == "clarification_required" and not result["steps"]
        else:
            assert result["outcome"] == "insufficient_evidence" and not result["resume_token"]
        assert not result["proposed_ticket"]


def test_insert_failure(tmp_path: Path, pause: Investigation) -> None:
    """A failed insert records approval and failure without publishing a ticket."""
    with checkpoint_store(tmp_path) as saver:
        saver.conn.execute("""CREATE TRIGGER unavailable BEFORE INSERT ON simulated_tickets
                              BEGIN SELECT RAISE(ABORT, 'private-marker'); END""")
    failed = _review(tmp_path, pause)
    assert failed["reason"] == "ticket_creation_failed" and failed["ticket_id"] is None
    assert failed["history"] == ["proposed", "approved", "ticket_creation_failed"]
    assert "private-marker" not in json.dumps(failed) and not _rows(tmp_path)
    assert _review(tmp_path, pause)["reason"] == "invalid_resume"


def test_history_failure(tmp_path: Path, pause: Investigation) -> None:
    """An unauditable write rolls back both ticket and claim consumption."""
    with checkpoint_store(tmp_path) as saver:
        saver.conn.execute("""CREATE TRIGGER unavailable BEFORE INSERT ON escalation_history
                              BEGIN SELECT RAISE(ABORT, 'private-marker'); END""")
    failed = _review(tmp_path, pause)
    assert failed["reason"] == "checkpoint_failure" and not _rows(tmp_path)
    assert "private-marker" not in json.dumps(failed)
    with checkpoint_store(tmp_path) as saver:
        saver.conn.execute("DROP TRIGGER unavailable")
    assert _review(tmp_path, pause, "reject")["outcome"] == "escalation_rejected"
    assert not _rows(tmp_path)


def test_post_commit_failure(tmp_path: Path, pause: Investigation,
                             monkeypatch: pytest.MonkeyPatch) -> None:
    """A failed final graph write must not hide or repeat a committed ticket."""
    def fail(*args: object, **kwargs: object) -> None:
        """Simulate an unavailable checkpoint writer."""
        raise sqlite3.Error("private-marker")

    with monkeypatch.context() as patch:
        patch.setattr(SqliteSaver, "put", fail)
        failed = _review(tmp_path, pause)
    assert failed["reason"] == "checkpoint_failure" and failed["ticket_id"]
    assert failed["history"][-1] == "ticket_created"
    assert _review(tmp_path, pause)["outcome"] == "controlled_failure"
    assert len(_rows(tmp_path)) == 1
