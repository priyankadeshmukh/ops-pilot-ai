"""Exercise real SQLite graph checkpoints with offline providers and isolated files."""

import json
import sqlite3
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock

import httpx
import pytest

from src import agent_tools
from src.agent_model import AgentModel
from src.chat_model import ChatModel
from src.investigation import Investigation, Limits, resume_investigation
from src.investigation_store import checkpoint_store
from tests.test_investigation import Replay, envelope, finish, request_tool

LOOKUP = request_tool("get_incident", {"incident_id": "INC-2026-0001"})
ASK = finish("clarification_required")
DONE = request_tool("finish_investigation", {"outcome": "completed"}, "terminal_2")


def _resume(client: Replay, pause: Investigation, *replies: dict, text: str = "Ember Vault",
            consent: bool = True) -> Investigation:
    """Continue with a newly constructed model and the original pause capability.

    Args:
        client: Isolated provider with a temporary index directory.
        pause: Result from the earlier segment.
        *replies: Scripted native choices.
        text: Synthetic clarification.
        consent: Permission for this segment.

    Returns:
        The real graph's cumulative outcome.
    """
    client.replies = list(replies)
    model = AgentModel(ChatModel("offline-chat-key", retries=0,
                                 transport=httpx.MockTransport(client.respond)))
    return resume_investigation(pause["thread_id"], text, resume_token=pause["resume_token"],
                                authorised_synthetic=consent, model=model, index=client.db)


def _names(request: dict) -> set[str]:
    """Inspect only tool names sent to the mocked provider."""
    return {tool["function"]["name"] for tool in request["tools"]}


@pytest.mark.parametrize("limits", [Limits(calls=1), Limits(iterations=2)])
def test_finish_only_after_lookup(tmp_path: Path, limits: Limits) -> None:
    """Either ceiling removes every investigation function from the next payload."""
    client = Replay(tmp_path)
    result = client.run(LOOKUP, DONE, question="Check INC-2026-0001", limits=limits)
    assert result["outcome"] == "completed"
    assert len(_names(client.requests[0])) == 5
    assert _names(client.requests[1]) == {"finish_investigation"}
    assert len(result["steps"]) == 1


@pytest.mark.parametrize("limits", [Limits(calls=0), Limits(iterations=1)])
def test_finish_only_no_evidence(tmp_path: Path, limits: Limits) -> None:
    """A restricted menu cannot manufacture evidence or compel a successful result."""
    client = Replay(tmp_path)
    result = client.run(DONE, limits=limits)
    assert _names(client.requests[0]) == {"finish_investigation"}
    assert result["outcome"] == "insufficient_evidence" and result["reason"] == "no_evidence"
    assert not result["steps"]


def test_restart_and_ledger(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Reopen the database and graph without re-executing a validated tool."""
    original = Mock(wraps=agent_tools.load_incidents)
    monkeypatch.setattr(agent_tools, "load_incidents", original)
    first = Replay(tmp_path)
    pause = first.run(LOOKUP, ASK, question="Check INC-2026-0001", limits=Limits(iterations=3, calls=1, output=256))
    assert pause["outcome"] == "clarification_required" and pause["resume_token"]
    assert pause["iterations"] == 2 and len(pause["steps"]) == 1
    second = Replay(tmp_path)
    complete = _resume(second, pause, DONE)
    assert complete["outcome"] == "completed" and complete["iterations"] == 3
    assert complete["thread_id"] == pause["thread_id"]
    assert complete["steps"] == pause["steps"] and original.call_count == 1
    assert complete["tokens_reserved"] > pause["tokens_reserved"]
    assert complete["elapsed_ms"] >= pause["elapsed_ms"]
    assert len(complete["chat_attempts"]) == 3
    assert float(second.ledger.read_text()) == pytest.approx(0.0003)
    request, = second.requests
    assert request["max_tokens"] == 256 and _names(request) == {"finish_investigation"}
    assert request["messages"][-1] == {"role": "user", "content": "Ember Vault"}
    assert pause["resume_token"] not in json.dumps(request)
    with checkpoint_store(tmp_path) as saver:
        latest = saver.get({"configurable": {"thread_id": pause["thread_id"]}})
        state = latest["channel_values"]
        assert state["outcome"] == "completed" and state["steps"] == complete["steps"]
        assert state["attempts"] == complete["chat_attempts"] and state["iterations"] == 3
        assert state["tokens_left"] == 96000 - complete["tokens_reserved"]


def test_isolation_and_replay(tmp_path: Path) -> None:
    """A wrong token, consumed capability or unrelated thread cannot access data."""
    client = Replay(tmp_path)
    a = client.run(LOOKUP, ASK, question="Lookup INC-2026-0001")
    b = client.run(ASK, question="Which service?")
    assert a["thread_id"] != b["thread_id"]
    other = Replay(tmp_path)
    invalid = _resume(other, {**b, "resume_token": a["resume_token"]})
    assert invalid["reason"] == "invalid_resume" and not invalid["steps"] and not other.requests
    assert _resume(other, b, DONE)["reason"] == "no_evidence"
    assert "INC-2026-0001" not in json.dumps(other.requests)
    assert _resume(other, a, DONE)["outcome"] == "completed"
    assert _resume(other, a, DONE)["reason"] == "invalid_resume"
    assert len(other.requests) == 2


def test_fresh_consent_and_privacy(tmp_path: Path) -> None:
    """A denied or unsafe resume leaves the original pause available for a valid retry."""
    client = Replay(tmp_path)
    a = client.run(ASK)
    other = Replay(tmp_path)
    assert _resume(other, a, consent=False)["reason"] == "consent_required"
    for text in ("client_secret=synthetic-marker", "offline-chat-key", "incident_id,title,service"):
        assert _resume(other, a, text=text)["reason"] == "invalid_question"
    assert not other.requests
    rejected = _resume(other, a, envelope("rejected-private-marker"))
    assert rejected["reason"] == "native_call_required"
    for path in tmp_path.glob("investigations.sqlite*"):
        data = path.read_bytes()
        for marker in ("offline-chat-key", "offline-embedding", "synthetic-marker",
                       a["resume_token"], "rejected-private-marker"):
            assert marker.encode() not in data


def test_no_duplicate_work(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A fresh call ID cannot repeat the same lookup after resumption."""
    original = Mock(wraps=agent_tools.load_incidents)
    monkeypatch.setattr(agent_tools, "load_incidents", original)
    pause = Replay(tmp_path).run(LOOKUP, ASK, question="Check INC-2026-0001")
    repeated = request_tool("get_incident", {"incident_id": "INC-2026-0001"}, "other")
    result = _resume(Replay(tmp_path), pause, repeated)
    assert result["reason"] == "duplicate_tool_request" and original.call_count == 1
    assert result["steps"] == pause["steps"]


def test_new_tool_after_resume(tmp_path: Path) -> None:
    """Resume with a new incident ID and enforce the remaining decision allowance."""
    pause = Replay(tmp_path).run(ASK, limits=Limits(iterations=3))
    client = Replay(tmp_path)
    result = _resume(client, pause, LOOKUP, DONE, text="INC-2026-0001")
    assert result["outcome"] == "completed" and result["iterations"] == 3
    assert len(_names(client.requests[0])) == 5
    assert _names(client.requests[1]) == {"finish_investigation"}
    assert result["steps"][0]["result"]["items"][0]["status"] == "Resolved"


def test_resume_tokens_and_cost_limit(tmp_path: Path) -> None:
    """Restore prior token debits and consult the shared USD ledger on each restart."""
    client = Replay(tmp_path)
    cost = client.run(401)["tokens_reserved"]
    tight = client.run(ASK, limits=Limits(tokens=cost))
    other = Replay(tmp_path)
    assert _resume(other, tight, DONE)["reason"] == "token_limit"
    normal = client.run(ASK)
    client.ledger.write_text("10")
    assert _resume(other, normal, DONE)["reason"] == "budget_exceeded"
    assert not other.requests


def test_simultaneous_resume(tmp_path: Path) -> None:
    """Only one competing claimant may dispatch a billable continuation."""
    pause = Replay(tmp_path).run(LOOKUP, ASK, question="Check INC-2026-0001")
    clients = [Replay(tmp_path), Replay(tmp_path)]
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(_resume, client, pause, DONE) for client in clients]
        results = [future.result() for future in futures]
    assert sorted(r["outcome"] for r in results) == ["completed", "controlled_failure"]
    assert sum(len(c.requests) for c in clients) == 1


def test_checkpoint_damage(tmp_path: Path) -> None:
    """Fail safely without creating a replacement thread or disclosing local errors."""
    path = tmp_path / "investigations.sqlite"
    path.write_bytes(b"broken-checkpoint")
    client = Replay(tmp_path)
    result = client.run(ASK)
    assert result["reason"] == "checkpoint_failure" and not client.requests
    assert str(tmp_path) not in json.dumps(result)
    assert path.read_bytes() == b"broken-checkpoint"


def test_failed_resume_write(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A failed SQLite write must not cause an automatic replay of the pause."""
    from langgraph.checkpoint.sqlite import SqliteSaver

    pause = Replay(tmp_path).run(LOOKUP, ASK, question="Check INC-2026-0001")
    other = Replay(tmp_path)
    with monkeypatch.context() as patch:
        patch.setattr(SqliteSaver, "put", Mock(side_effect=sqlite3.Error("private-marker")))
        failed = _resume(other, pause, DONE)
    assert failed["reason"] == "checkpoint_failure" and "private-marker" not in json.dumps(failed)
    assert _resume(other, pause, DONE)["reason"] == "invalid_resume"
    assert len(other.requests) <= 1


def test_process_restart(tmp_path: Path) -> None:
    """Exit the writer process, then resume from SQLite using only a private pipe."""
    # No capability appears in command arguments, files or displayed test output.
    script = """
import json, sys
from pathlib import Path
from tests.test_investigation_store import Replay, LOOKUP, ASK
pause = Replay(Path(sys.argv[1])).run(LOOKUP, ASK, question="Check INC-2026-0001")
assert pause['outcome'] == 'clarification_required'
sys.stdout.write(json.dumps([pause['thread_id'], pause['resume_token']]))
"""
    completed = subprocess.run([sys.executable, "-B", "-c", script, str(tmp_path)],
                               capture_output=True, check=True, timeout=60)
    thread, token = json.loads(completed.stdout)
    client = Replay(tmp_path)
    model = AgentModel(ChatModel("offline-chat-key", retries=0,
                                 transport=httpx.MockTransport(client.respond)))
    client.replies = [DONE]
    result = resume_investigation(thread, "Ember Vault", resume_token=token,
                                  authorised_synthetic=True, index=client.db, model=model)
    assert result["outcome"] == "completed" and result["iterations"] == 3
    assert result["steps"][0]["result"]["items"][0]["status"] == "Resolved"
    assert len(client.requests) == 1


def test_multiple_pauses(tmp_path: Path) -> None:
    """A fresh pause rotates the capability and preserves the original decision cap."""
    first = Replay(tmp_path).run(ASK, limits=Limits(iterations=3))
    client = Replay(tmp_path)
    second = _resume(client, first, request_tool("finish_investigation", {
        "outcome": "clarification_required", "need": "incident"}, "terminal_2"))
    assert second["resume_token"] and second["resume_token"] != first["resume_token"]
    assert _resume(client, first, DONE)["reason"] == "invalid_resume"
    last = _resume(client, second, request_tool("finish_investigation", {
        "outcome": "clarification_required", "need": "symptoms"}, "terminal_3"))
    assert last["outcome"] == "clarification_required" and last["resume_token"] is None
    assert last["iterations"] == 3 and _names(client.requests[-1]) == {"finish_investigation"}


def test_no_extra_lookup_after_resume(tmp_path: Path) -> None:
    """A model ignoring the restricted menu cannot override cumulative tool limits."""
    pause = Replay(tmp_path).run(LOOKUP, ASK, question="Check INC-2026-0001", limits=Limits(calls=1))
    client = Replay(tmp_path)
    result = _resume(client, pause, request_tool("get_incident_analytics", {}, "another"))
    assert _names(client.requests[0]) == {"finish_investigation"}
    assert result["reason"] == "tool_limit" and result["steps"] == pause["steps"]
