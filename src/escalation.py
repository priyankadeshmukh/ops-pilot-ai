"""Derive bounded simulated tickets from approved local evidence, never model prose."""

import json
import re
from typing import Literal, TypedDict


class Ticket(TypedDict):
    """Immutable-by-comparison proposal shown to a human before local creation."""

    investigation_id: str
    incident_id: str | None
    service: str
    severity: str
    reason: str
    evidence: list[dict]


Decision = Literal["approve", "reject"]


def canonical(ticket: Ticket) -> str:
    """Encode a proposal for exact comparison independent of object key order.

    Args:
        ticket: Complete reviewed payload. No filtering of unexpected fields.

    Returns:
        Deterministic JSON with no implicit numerical or string conversions.

    Raises:
        ValueError: If the input is not a JSON object or contains nonfinite values.
        TypeError: For unsupported values.
    """
    if type(ticket) is not dict:
        raise ValueError("Invalid ticket")
    return json.dumps(ticket, sort_keys=True, separators=(",", ":"), allow_nan=False)


def propose(thread: str, question: str, steps: list[dict]) -> Ticket | None:
    """Select one unambiguous incident or an explicitly filtered service cohort.

    Args:
        thread: Server-generated reference.
        question: Latest screened user turn, never tool or model text.
        steps: Validated public results from the four read-only tools.

    Returns:
        Minimal evidence-backed proposal, or None for missing or ambiguous scope.
    """
    # A narrowly scoped request is a reason for human review, never approval.
    # Fail closed for hypotheticals, negation and compound or ambiguous requests.
    match = re.fullmatch(
        r"(?:please )?(?:escalate|request escalation for) (?:incident |service )?"
        r"(.+?)(?: for human review)?[.!]?", question.strip(), re.IGNORECASE)
    if not match:
        return None
    target = match.group(1)
    requested = re.fullmatch(r"INC-[0-9]{4}-[0-9]{4}", target.upper())
    facts = []
    cohorts = []
    for step in steps:
        data = step["result"]
        if data["status"] != "ok" or data["source"] != "data/incidents.csv":
            continue
        if step["kind"] == "incident_fact":
            row, = data["items"]
            if requested and row["incident_id"] == target.upper():
                facts.append((data, row))
        elif step["kind"] == "computed_analytics" and step["filters"].get("service"):
            cohorts.append(step)
    if len(facts) > 1:
        return None
    if facts:
        data, row = facts[0]
        return Ticket(investigation_id=thread, incident_id=row["incident_id"],
                      service=row["service"], severity=row["severity"],
                      reason=f"User requested review of the recorded {row['status']} status at the incident snapshot.",
                      evidence=[{"source": data["source"], "snapshot": data["snapshot"],
                                 "evidence_id": row["evidence_id"], "status": row["status"]}])
    if requested or len(cohorts) != 1:
        return None
    step = cohorts[0]
    data = step["result"]
    service = step["filters"]["service"]
    if service.casefold() != target.casefold() or set(data["metrics"]["services"]) != {service}:
        return None
    # A cohort has no single incident priority unless the selection fixes it.
    return Ticket(investigation_id=thread, incident_id=None, service=service,
                  severity=step["filters"].get("severity") or "unknown",
                  reason="User requested review of incident volume for the selected service and filters.",
                  evidence=[{"source": data["source"], "snapshot": data["snapshot"],
                             "evidence_id": data["evidence_id"], "filters": step["filters"],
                             "total": data["metrics"]["kpis"]["total"]}])
