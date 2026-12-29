"""Exercise incident identity boundaries using SQLite and scripted offline decisions."""

import json
from pathlib import Path
from unittest.mock import Mock

import pytest

from src import agent_tools
from src.investigation import Limits
from tests.test_investigation_store import DONE, LOOKUP, Replay, _resume, request_tool


@pytest.mark.parametrize("question", [
    "What is the status of the incident?", "Is this incident resolved?",
    "Please check the incident status.", "Status for incident INC-2026-12345?",
])
def test_missing_status_id(tmp_path: Path, question: str) -> None:
    """Ask locally, then restart with a user-supplied identity and fresh consent."""
    client = Replay(tmp_path)
    pause = client.run(LOOKUP, question=question, limits=Limits(iterations=2, calls=1))
    assert pause["outcome"] == "clarification_required" and pause["reason"] == "incident"
    assert pause["resume_token"] and not pause["steps"] and not client.requests
    assert not client.ledger.exists() and pause["iterations"] == 0
    other = Replay(tmp_path)
    denied = _resume(other, pause, text="INC-2026-0001", consent=False)
    assert denied["reason"] == "consent_required" and not other.requests
    result = _resume(other, pause, LOOKUP, DONE, text="inc-2026-0001")
    assert result["outcome"] == "completed" and result["thread_id"] == pause["thread_id"]
    assert result["trace"]["trace_id"] == pause["trace"]["trace_id"]
    assert result["steps"][0]["result"]["items"][0]["status"] == "Resolved"
    assert len(other.requests) == 2 and other.requests[0]["messages"][1]["content"] == question
    assert _resume(other, pause, LOOKUP)["reason"] == "invalid_resume"


def test_missing_again(tmp_path: Path) -> None:
    """A service alone cannot identify the user's specific incident."""
    client = Replay(tmp_path)
    pause = client.run(question="What is the status of the incident?")
    again = _resume(client, pause, LOOKUP, text="Ember Vault")
    assert again["reason"] == "incident" and not client.requests
    assert again["resume_token"] and again["resume_token"] != pause["resume_token"]


def test_reject_first_guess(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A syntactically plausible ID, even a real one, is never sufficient authority."""
    load = Mock(wraps=agent_tools.load_incidents)
    monkeypatch.setattr(agent_tools, "load_incidents", load)
    client = Replay(tmp_path)
    guesses = [request_tool("get_incident", {"incident_id": f"INC-2026-{i:04}"}, f"candidate_{i}")
               for i in range(1, 6)]
    pause = client.run(*guesses, question="Check my support case")
    assert pause["reason"] == "incident" and pause["resume_token"]
    assert not load.called and len(client.requests) == 1 and not pause["steps"]
    assert "INC-2026-0001" not in json.dumps(pause)
    resumed = _resume(client, pause, LOOKUP, DONE, text="INC-2026-0001")
    assert resumed["outcome"] == "completed" and load.call_count == 1
    assert "candidate_1" not in json.dumps(client.requests)


@pytest.mark.parametrize("filters,question", [
    ({"service": "Ember Vault"}, "Find related Ember Vault incidents and inspect the latest"),
    ({"symptoms": "snapshot job stalled"}, "Find cases where the snapshot job stalled"),
])
def test_verified_result(tmp_path: Path, filters: dict, question: str) -> None:
    """Scope-matched synthetic records can supply an ID without guessing one."""
    search = next(t for t in agent_tools.build_tools() if t.name == "search_similar_incidents")
    identity = search.invoke(filters)["items"][0]["incident_id"]
    result = Replay(tmp_path).run(request_tool("search_similar_incidents", filters, "search"),
                                  request_tool("get_incident", {"incident_id": identity}), DONE,
                                  question=question)
    assert result["outcome"] == "completed"
    assert result["steps"][1]["filters"]["incident_id"] == identity


def test_unrelated_history(tmp_path: Path) -> None:
    """An agent-selected unrelated cohort cannot supply a target for a lookup."""
    filters = {"service": "Ember Vault"}
    search = next(t for t in agent_tools.build_tools() if t.name == "search_similar_incidents")
    identity = search.invoke(filters)["items"][0]["incident_id"]
    result = Replay(tmp_path).run(request_tool("search_similar_incidents", filters, "search"),
                                  request_tool("get_incident", {"incident_id": identity}),
                                  question="Review Lumen Gate incidents")
    assert result["reason"] == "incident" and len(result["steps"]) == 1
    assert result["evidence_status"] == "tool_evidence_only"


def test_no_guess_after_empty(tmp_path: Path) -> None:
    """A missing supplied ID terminates locally without a speculative follow-up."""
    client = Replay(tmp_path)
    missing = request_tool("get_incident", {"incident_id": "INC-2026-9999"}, "missing")
    result = client.run(missing, LOOKUP, question="Check INC-2026-9999")
    assert result["reason"] == "incident_not_found" and len(client.requests) == 1
    assert result["steps"][0]["result"]["status"] == "empty"
    both = client.run(missing, LOOKUP, DONE, question="Compare INC-2026-9999 and INC-2026-0001")
    assert len(both["steps"]) == 2 and both["reason"] == "missing_incident_evidence"


def test_approved_without_scan(tmp_path: Path) -> None:
    """A published document's approval cannot establish the index scan time."""
    client = Replay(tmp_path)
    client.db.refresh()
    (tmp_path / "scan.json").unlink()
    query = request_tool("search_knowledge_base", {"query": "Ember Vault snapshot recovery",
                                                   "document_id": "RB-EV"})
    result = client.run(query, DONE)
    knowledge = result["steps"][0]["result"]
    assert knowledge["freshness"]["stale"] is None
    assert any(h["metadata"]["document_status"] == "Approved" for h in knowledge["items"])
    assert result["reason"] == "knowledge_unverified"
    refresh = client.db.refresh()
    assert not refresh["published"] and refresh["requests"] == 0
    fresh = client.run(query, DONE)
    assert fresh["steps"][0]["result"]["revision"] == knowledge["revision"]
    assert fresh["outcome"] == "completed"


def test_status_analytics(tmp_path: Path) -> None:
    """An aggregate status breakdown does not require a particular ID."""
    result = Replay(tmp_path).run(request_tool("get_incident_analytics", {}), DONE,
                                  question="Show the incident status breakdown by service")
    assert result["outcome"] == "completed" and result["steps"][0]["kind"] == "computed_analytics"
