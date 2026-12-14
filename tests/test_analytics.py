"""Verify snapshot analytics using small validated records and the default CSV."""

import json
from datetime import date, datetime
from io import StringIO

import pandas as pd
import pytest

from src.analytics import (
    analytics_summary,
    calculate_kpis,
    count_by_severity,
    daily_trend,
    filter_incidents,
    recurring_incidents,
    service_metrics,
)
from src.data_loader import load_incidents

DAY = date(2026, 1, 2)


@pytest.fixture
def incidents() -> pd.DataFrame:
    """Load deliberately unordered incidents spanning UTC day boundaries.

    Returns:
        Five incidents with two resolutions lasting 25.5 and 0.5 hours.
    """
    csv = StringIO(
        "incident_id,title,description,service,category,severity,status,created_at,"
        "resolved_at,assigned_team,root_cause,resolution_notes,extra\n"
        "id3,Delay,private,A,Ops,P2,In Progress,2026-01-02T23:59:59.999999999Z,,Red,,,secret\n"
        "id1,Delay,private,A,Ops,P1,Resolved,2026-01-01T23:59:59Z,"
        "2026-01-03T01:29:59Z,Red,cause,fix,secret\n"
        "id2,Delay,private,A,Ops,P1,Open,2026-01-02T00:00:00Z,,Red,,,secret\n"
        "id4,Delay,private,B,Ops,P3,Resolved,2026-01-03T00:00:00Z,"
        "2026-01-03T00:30:00Z,Blue,cause,fix,secret\n"
        "id5,Outage,private,A,Ops,P2,Open,2026-01-02T12:00:00Z,,Blue,,,secret\n"
    )
    return load_incidents(csv, snapshot_date=date(2026, 1, 3))


def test_combined_filters(incidents: pd.DataFrame) -> None:
    """Check intersection across fields and multiple allowed values per field.

    Args:
        incidents: Validated sample from pytest.
    """
    selected = filter_incidents(
        incidents, start_date=DAY, end_date=DAY, severity=["P1", "P2"],
        service="A", status=["Open", "In Progress"], assigned_team="Red",
    )
    assert selected["incident_id"].tolist() == ["id3", "id2"]
    assert analytics_summary(selected) == {
        "kpis": {"total": 2, "open": 1, "in_progress": 1, "resolved": 0,
                 "unresolved": 2, "p1": 1, "mttr_hours": None},
        "daily_trend": {"2026-01-02": 2},
        "severity": {"P1": 1, "P2": 1, "P3": 0, "P4": 0},
        "services": {"A": {"total": 2, "backlog": 2}},
        "recurrence": {"groups": 1, "incidents": 2},
    }


@pytest.mark.parametrize(("filters", "expected"), [
    ({"start_date": DAY}, ["id3", "id2", "id4", "id5"]),
    ({"end_date": DAY}, ["id3", "id1", "id2", "id5"]),
    ({"start_date": DAY, "end_date": DAY}, ["id3", "id2", "id5"]),
    ({"service": ["B"]}, ["id4"]),
    ({"severity": "P1"}, ["id1", "id2"]),
    ({"status": "Open"}, ["id2", "id5"]),
    ({"assigned_team": "Blue"}, ["id4", "id5"]),
    ({"severity": []}, []),
])
def test_individual_filters(
    incidents: pd.DataFrame, filters: dict, expected: list[str]
) -> None:
    """Check inclusive UTC limits, exact selections and source ordering.

    Args:
        incidents: Validated sample from pytest.
        filters: Keyword arguments expanded into the filter call.
        expected: Matching IDs in input order.
    """
    assert filter_incidents(incidents, **filters)["incident_id"].tolist() == expected


def test_invalid_dates(incidents: pd.DataFrame) -> None:
    """Reject reversed dates and timestamps with an implicit time of day.

    Args:
        incidents: Validated sample from pytest.
    """
    with pytest.raises(ValueError, match="start_date"):
        filter_incidents(incidents, start_date=DAY, end_date=date(2026, 1, 1))
    with pytest.raises(ValueError, match="calendar"):
        filter_incidents(incidents, start_date=datetime(2026, 1, 1, 12))


def test_kpis_and_mttr(incidents: pd.DataFrame) -> None:
    """Count all P1s and average only completed durations, even across days.

    Args:
        incidents: Validated sample from pytest.
    """
    assert calculate_kpis(incidents) == {
        "total": 5, "open": 2, "in_progress": 1, "resolved": 2,
        "unresolved": 3, "p1": 2, "mttr_hours": 13.0,
    }
    # A creation filter retains the eventual resolution at the snapshot.
    early = filter_incidents(incidents, end_date=date(2026, 1, 1))
    assert calculate_kpis(early)["mttr_hours"] == 25.5


def test_group_counts(incidents: pd.DataFrame) -> None:
    """Check creation trends, zero severity buckets and per-service backlog.

    Args:
        incidents: Validated sample from pytest.
    """
    assert list(daily_trend(incidents).items()) == [
        ("2026-01-01", 1), ("2026-01-02", 3), ("2026-01-03", 1),
    ]
    assert count_by_severity(incidents) == {"P1": 2, "P2": 2, "P3": 1, "P4": 0}
    assert service_metrics(incidents) == {
        "A": {"total": 4, "backlog": 3}, "B": {"total": 1, "backlog": 0},
    }


def test_recurrence(incidents: pd.DataFrame) -> None:
    """Separate equal titles across services and exclude singleton symptoms.

    Args:
        incidents: Validated sample from pytest.
    """
    assert recurring_incidents(incidents) == [
        {"service": "A", "title": "Delay", "count": 3,
         "incident_ids": ["id1", "id2", "id3"]},
    ]
    selected = filter_incidents(incidents, assigned_team="Blue")
    assert recurring_incidents(selected) == []


def test_empty_selection(incidents: pd.DataFrame) -> None:
    """Return valid JSON with zero counts and unavailable MTTR for no matches.

    Args:
        incidents: Validated sample from pytest.
    """
    empty = filter_incidents(incidents, service="Missing")
    assert recurring_incidents(empty) == []
    assert json.loads(json.dumps(analytics_summary(empty), allow_nan=False)) == {
        "kpis": {"total": 0, "open": 0, "in_progress": 0, "resolved": 0,
                 "unresolved": 0, "p1": 0, "mttr_hours": None},
        "daily_trend": {},
        "severity": {"P1": 0, "P2": 0, "P3": 0, "P4": 0},
        "services": {},
        "recurrence": {"groups": 0, "incidents": 0},
    }


def test_summary_and_immutability(incidents: pd.DataFrame) -> None:
    """Keep outputs deterministic, omit record content and isolate edits.

    Args:
        incidents: Validated sample from pytest.
    """
    original = incidents.copy(deep=True)
    summary = analytics_summary(incidents)
    encoded = json.dumps(summary, allow_nan=False)
    for value in ("private", "secret", "cause", "fix", "Delay", "id1", "Red"):
        assert value not in encoded
    reversed_rows = incidents.iloc[::-1]
    assert json.dumps(analytics_summary(reversed_rows), allow_nan=False) == encoded
    assert recurring_incidents(reversed_rows) == recurring_incidents(incidents)
    selected = filter_incidents(incidents)
    pd.testing.assert_frame_equal(selected, original)
    selected.loc[0, "title"] = "Changed"
    pd.testing.assert_frame_equal(incidents, original)


def test_default_snapshot() -> None:
    """Reconcile aggregates with independent counts from the bundled CSV."""
    frame = load_incidents()
    assert calculate_kpis(frame) == {
        "total": 200, "open": 15, "in_progress": 25, "resolved": 160,
        "unresolved": 40, "p1": 10, "mttr_hours": pytest.approx(57.4),
    }
    assert count_by_severity(frame) == {"P1": 10, "P2": 46, "P3": 91, "P4": 53}
    assert len(daily_trend(frame)) == 90
    assert sum(daily_trend(frame).values()) == 200
    assert sum(row["backlog"] for row in service_metrics(frame).values()) == 40
    assert len(recurring_incidents(frame)) == 10
