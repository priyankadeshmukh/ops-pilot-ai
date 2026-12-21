"""Protect released-answer diagnostics from leaking model data or miscounting fallback."""

import json
from dataclasses import replace

import pytest

from scripts.diagnose_validation import inspect_turn
from src.retrieval import Hit
from src.troubleshooting import Turn, evidence_id


@pytest.fixture
def turn() -> Turn:
    """Provide an evidence-only result with one approved synthetic procedure."""
    hit = Hit("record", "chunk", "Require two readings. Restart the worker.",
              {"document_id": "RB-AA", "section": "A1", "document_type": "runbook",
               "section_status": "Approved"})
    return Turn("How do we restart?", "evidence_only", "", (hit,), "missing_prerequisite",
                cited=(hit,))


def test_schema_details(turn: Turn) -> None:
    """Only known field paths and error codes may survive malformed generation."""
    raw = {"answer": {"private-body": 1}, "private-key": "private-value"}
    result = inspect_turn(turn, {"generation": raw})
    assert "private" not in json.dumps(result)
    assert {"path": ["answer"], "error": "string_type"} in result["schema"]
    assert {"path": ["*"], "error": "extra_forbidden"} in result["schema"]


def test_evidence_only(turn: Turn) -> None:
    """Source evidence and deterministic local answers never count as generated successes."""
    raw = {"answer": "Restart the worker.", "evidence_ids": [evidence_id(turn.evidence[0])]}
    replies = {"generation": raw, "verification": {"supported": True, "complete": False}}
    result = inspect_turn(turn, replies)
    assert result["released_refs"] == result["resolved_refs"] == ["RB-AA A1"]
    assert not result["generated"] and result["state"] == "evidence_only"
    assert result["complete"] is False and "worker" not in json.dumps(result)
    assert inspect_turn(replace(turn, state="answer", validation="verified"), replies)["generated"]
    assert not inspect_turn(replace(turn, state="answer", validation="cited_case_extracts"), replies)["generated"]


def test_private_output(turn: Turn) -> None:
    """Neither prose nor unknown identifiers may enter diagnostic output."""
    raw = {"answer": "INC-2031-1234,hidden,value", "evidence_ids": ["hidden-reference"]}
    report = inspect_turn(turn, {"generation": raw})
    assert not report["resolved_refs"] and "supported" not in report
    assert "hidden" not in json.dumps(report) and "1234" not in json.dumps(report)
