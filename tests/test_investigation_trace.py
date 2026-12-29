"""Verify local observability and escalation boundaries with offline providers."""

import json
from pathlib import Path
from unittest.mock import Mock

import httpx
import pytest

from src import agent_tools, investigation_store
from src.investigation import investigate
from src.document_loader import LocalMarkdownConnector
from tests.test_knowledge_index import source
from tests.test_escalation import ESCALATE, _review, _rows
from tests.test_investigation_store import ASK, DONE, LOOKUP, Replay, _resume, finish, request_tool

REQUEST = "Please escalate INC-2026-0001 for human review."
SEARCH = request_tool("search_knowledge_base", {"query": "QD-IDX-429"})


@pytest.mark.parametrize("question", [
    "What is the status of INC-2026-0001?", "Review INC-2026-0001",
    "Don't escalate INC-2026-0001", "Should we escalate INC-2026-0001?",
    "Escalate INC-2026-0001 if unresolved", "Escalate INC-2026-0001 and INC-2026-0002",
    "Escalate Ember Vault",
])
def test_unjustified_disposition(tmp_path: Path, question: str) -> None:
    """Evidence alone cannot turn a model suggestion into a human review request."""
    call = (request_tool("get_incident_analytics", {}) if question == "Escalate Ember Vault"
            else LOOKUP)
    result = Replay(tmp_path).run(call, ESCALATE, question=question)
    assert result["outcome"] == "insufficient_evidence"
    assert result["reason"] == "escalation_not_justified"
    assert result["evidence_status"] == "tool_evidence_only"
    assert not result["proposed_ticket"] and not result["resume_token"] and not _rows(tmp_path)


def test_trace_resume(tmp_path: Path) -> None:
    """A fresh graph retains counts and safe activity without exposing state or identifiers."""
    client = Replay(tmp_path)
    lookup = request_tool("get_incident", {"incident_id": "INC-2026-0001"}, "private-marker")
    pause = client.run(lookup, ASK, question="Inspect synthetic-marker INC-2026-0001")
    result = _resume(Replay(tmp_path), pause, DONE)
    trace = result["trace"]
    assert trace["trace_id"] == pause["trace"]["trace_id"] != result["thread_id"]
    assert trace["model_requests"] == 3 and trace["input_tokens"] == 270
    assert trace["output_tokens"] == 30 and trace["reported_usd"] == pytest.approx(0.0003)
    assert trace["reserved_usd"] > trace["reported_usd"] and trace["estimated_usd"] == 0
    assert trace["reserved_tokens"] == result["tokens_reserved"]
    assert [e["status"] for e in trace["events"] if e["event"] == "checkpoint"] == [
        "paused", "resumed", "saved"]
    tool, = [e for e in trace["events"] if e["event"] == "tool"]
    assert tool["status"] == "ok" and tool["duration_ms"] >= 0
    assert [e["tool"] for e in trace["events"] if e["event"] == "selected"] == [
        "get_incident", "finish_investigation", "finish_investigation"]
    assert trace["outcome"] == "completed"
    for marker in ("synthetic-marker", "private-marker", "INC-2026", "Ember Vault",
                   "offline-chat-key", pause["resume_token"], pause["thread_id"], "arguments"):
        assert marker not in json.dumps(trace)
    denied = _resume(client, pause, DONE)["trace"]
    assert denied["trace_id"] != trace["trace_id"] and denied["model_requests"] == 0


@pytest.mark.parametrize("decision", ["approve", "reject"])
def test_review_trace(tmp_path: Path, decision: str) -> None:
    """Expose committed review outcomes without disclosing the proposal or capability."""
    pause = Replay(tmp_path).run(LOOKUP, ESCALATE, question=REQUEST)
    receipt = _review(tmp_path, pause, decision)
    trace = receipt["trace"]
    assert trace["trace_id"] == pause["trace"]["trace_id"]
    assert trace["model_requests"] == 2
    assert [e["status"] for e in trace["events"] if e["event"] == "review"] == receipt["history"]
    assert pause["resume_token"] not in json.dumps(trace) and "INC-2026" not in json.dumps(trace)


def test_unknown_cost(tmp_path: Path) -> None:
    """Account for retries and missing usage without reporting reserved USD as actual."""
    client = Replay(tmp_path)
    trace = client.run(429, ASK, retries=1)["trace"]
    assert trace["model_requests"] == 2 and trace["missing_token_reports"] == 1
    assert trace["reported_usd"] == 0.0001 and trace["estimated_usd"] > 0
    assert trace["estimated_usd"] + trace["reported_usd"] == pytest.approx(float(client.ledger.read_text()))
    assert "private-marker" not in json.dumps(trace)


def test_activity_failures(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Distinguish empty, failed, rejected and inaccessible activity with safe codes."""
    client = Replay(tmp_path)
    empty = client.run(request_tool("get_incident", {"incident_id": "INC-2026-9999"}), finish(),
                       question="Check INC-2026-9999")
    assert any(e.get("status") == "empty" for e in empty["trace"]["events"])
    monkeypatch.setattr(agent_tools, "load_incidents", Mock(side_effect=OSError("private-marker")))
    failed = client.run(LOOKUP, question="Check INC-2026-0001")["trace"]
    assert any(e.get("diagnostic") == "tool_failure" and e["event"] == "tool" for e in failed["events"])
    assert "private-marker" not in json.dumps(failed)
    assert investigate("example")["trace"]["diagnostic"] == "consent_required"
    (tmp_path / "broken").write_text("private-marker")
    broken = Replay(tmp_path / "broken").run(LOOKUP, question="Check INC-2026-0001")["trace"]
    assert {"event": "checkpoint", "status": "failed"} in broken["events"]
    assert broken["model_requests"] == 0 and "private-marker" not in json.dumps(broken)


def test_secret_screening(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Credential-like call identifiers and tool fields cannot reach another model turn."""
    marker = "gho_" + "example" * 3
    client = Replay(tmp_path)
    bad = client.run(request_tool("get_incident_analytics", {}, marker))
    assert bad["reason"] == "invalid_tool_call" and marker not in json.dumps(bad)
    row = agent_tools._incidents(agent_tools.Lookup(incident_id="INC-2026-0001"))
    row["items"][0]["title"] = marker
    monkeypatch.setattr(agent_tools, "_incidents", Mock(return_value=row))
    result = client.run(LOOKUP, question="Check INC-2026-0001")
    assert result["reason"] == "unsafe_payload" and not result["steps"]
    assert len(client.requests) == 2 and marker not in json.dumps(result)


@pytest.mark.parametrize("changed", [False, True])
def test_embedding_usage_and_scan_expiry(tmp_path: Path, changed: bool) -> None:
    """Capture real adapter telemetry and refuse stale evidence before another paid turn."""
    client = Replay(tmp_path)
    client.db.refresh()
    pause = client.run(SEARCH, ASK)
    trace = pause["trace"]
    assert trace["embedding_requests"] == 1 and trace["embedding_tokens"] == 3
    assert trace["reported_usd"] == pytest.approx(0.000201)
    if changed:
        root = tmp_path / "replacement"
        for folder in ("runbooks", "postmortems", "troubleshooting"):
            (root / folder).mkdir(parents=True)
        source(root / "runbooks/new.md", "RB-AA", "Check QD-IDX-429.")
        client.db.refresh(LocalMarkdownConnector(root))
    else:
        scan = tmp_path / "scan.json"
        metadata = json.loads(scan.read_text())
        metadata["last_successful_scan"] = "2000-01-01T00:00:00+00:00"
        scan.write_text(json.dumps(metadata))
    result = _resume(client, pause, DONE)
    expected = "revision_changed" if changed else "knowledge_unverified"
    assert result["reason"] == expected and len(client.requests) == 2
    client.db.adapter.retries = 0
    client.db.adapter.transport = httpx.MockTransport(lambda request: httpx.Response(503))
    failure = client.run(SEARCH)["trace"]
    assert failure["embedding_requests"] == 1 and failure["estimated_usd"] > 0
    assert failure["diagnostic"] == "tool_failure"


def test_independent_storage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Rebuild and retire index records while preserving tickets and live pause claims."""
    index = tmp_path / "knowledge_index"
    monkeypatch.setattr(investigation_store, "DEFAULT_STORE", index)
    client = Replay(index)
    approved = client.run(LOOKUP, ESCALATE, question=REQUEST)
    receipt = _review(index, approved)
    pause = client.run(LOOKUP, ESCALATE, question=REQUEST)
    root = tmp_path / "input"
    for folder in ("runbooks", "postmortems", "troubleshooting"):
        (root / folder).mkdir(parents=True)
    source(root / "runbooks/first.md", "RB-AA")
    source(root / "runbooks/second.md", "RB-BB")
    connector = LocalMarkdownConnector(root)
    client.db.refresh(connector)
    (root / "runbooks/second.md").unlink()
    assert client.db.refresh(connector, rebuild=True)["deleted"] == 1
    assert not (index / "investigations.sqlite").exists()
    # Simulate disposal of the whole isolated index without touching the ledger outside this fixture.
    index.rename(tmp_path / "retired")
    assert _review(index, pause, "reject")["outcome"] == "escalation_rejected"
    row, = _rows(tmp_path / "week3")
    assert row[1] == receipt["ticket_id"]


def test_settlement_failure(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A failed ledger settlement preserves the reservation and observed usage."""
    from src import agent_model

    write = agent_model.atomic_json

    def reserve_only(path: Path, value: float) -> None:
        """Simulate loss of write access after dispatch."""
        if path.exists():
            raise OSError("private-marker")
        write(path, value)

    monkeypatch.setattr(agent_model, "atomic_json", reserve_only)
    client = Replay(tmp_path)
    trace = client.run(LOOKUP, question="Check INC-2026-0001")["trace"]
    assert trace["model_requests"] == 1 and trace["reported_usd"] == 0.0001
    assert trace["diagnostic"] == "settlement_failed" and "private-marker" not in json.dumps(trace)
    assert float(client.ledger.read_text()) == trace["reserved_usd"]


@pytest.mark.parametrize("field", ["snapshot", "source"])
def test_provenance_required(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, field: str) -> None:
    """A matching incident ID cannot legitimise an unexpected source or snapshot."""
    client = Replay(tmp_path)
    row = agent_tools._incidents(agent_tools.Lookup(incident_id="INC-2026-0001"))
    row[field] = "private-marker"
    monkeypatch.setattr(agent_tools, "_incidents", Mock(return_value=row))
    result = client.run(LOOKUP, ESCALATE, question=REQUEST)
    assert result["trace"]["diagnostic"] == "evidence_invalid"
    assert len(client.requests) == 1 and not result["steps"] and not result["proposed_ticket"]
    assert "private-marker" not in json.dumps(result)


def test_clarification_does_not_imply_escalation(tmp_path: Path) -> None:
    """An earlier request cannot override later user intent after restart."""
    client = Replay(tmp_path)
    pause = client.run(LOOKUP, ASK, question=REQUEST)
    suggest = request_tool("finish_investigation", {"outcome": "escalation_recommended"}, "terminal_2")
    result = _resume(client, pause, suggest, text="Just show me the status.")
    assert result["reason"] == "escalation_not_justified" and not result["resume_token"]
