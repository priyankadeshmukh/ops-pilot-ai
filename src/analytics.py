"""Compute deterministic metrics for a validated OpsPilot incident snapshot.

Filter once and pass that same frame to each view. The loader guarantees unique
IDs and UTC timestamps, so each selected row contributes exactly one incident.
"""

from collections.abc import Collection
from datetime import date, datetime
from math import fsum

import pandas as pd

Selection = str | Collection[str] | None
BACKLOG_STATUSES = ("Open", "In Progress")


def filter_incidents(
    incidents: pd.DataFrame,
    *,
    start_date: date | None = None,
    end_date: date | None = None,
    severity: Selection = None,
    service: Selection = None,
    status: Selection = None,
    assigned_team: Selection = None,
) -> pd.DataFrame:
    """Select incidents matching every supplied filter.

    Each categorical filter accepts one exact value or any of several values.
    None leaves a field unrestricted. An empty collection selects no rows.

    Args:
        incidents: Validated incident records.
        start_date: First UTC creation date to include.
        end_date: Last UTC creation date to include.
        severity: Severity levels to include.
        service: Service names to include.
        status: Snapshot statuses to include.
        assigned_team: Responsible teams to include.

    Returns:
        An independent copy with the original columns, index and row order.

    Raises:
        ValueError: If a boundary is not a calendar date or the range is reversed.
    """
    for boundary in (start_date, end_date):
        if boundary is not None and (
            not isinstance(boundary, date) or isinstance(boundary, datetime)
        ):
            raise ValueError("Creation date boundaries must be calendar dates.")
    if start_date and end_date and start_date > end_date:
        raise ValueError("start_date must be on or before end_date.")

    mask = pd.Series(True, index=incidents.index)
    created = incidents["created_at"]
    if start_date:
        mask &= created >= pd.Timestamp(start_date, tz="UTC")
    if end_date:
        # Exclusive midnight preserves events in the final fractional second.
        mask &= created < pd.Timestamp(end_date, tz="UTC") + pd.Timedelta(days=1)

    for column, values in (
        ("severity", severity),
        ("service", service),
        ("status", status),
        ("assigned_team", assigned_team),
    ):
        if values is not None:
            # A Python string is iterable, but it represents one selection.
            mask &= incidents[column].isin([values] if isinstance(values, str) else values)
    return incidents.loc[mask].copy()


def calculate_kpis(incidents: pd.DataFrame) -> dict[str, int | float | None]:
    """Compute snapshot counts and mean time to resolution for one cohort.

    Args:
        incidents: Validated incidents after any creation and category filters.

    Returns:
        Counts across the selection and unrounded MTTR in hours. MTTR is
        None when no selected incident has been resolved.
    """
    counts = incidents["status"].value_counts()
    resolved = incidents.loc[incidents["status"].eq("Resolved")]
    mttr = None
    if not resolved.empty:
        durations = resolved["resolved_at"] - resolved["created_at"]
        # Sum elapsed seconds before converting to hours to retain partial days
        # and avoid rounding each incident individually.
        mttr = fsum(durations.dt.total_seconds()) / len(resolved) / 3600

    return {
        "total": len(incidents),
        "open": int(counts.get("Open", 0)),
        "in_progress": int(counts.get("In Progress", 0)),
        "resolved": len(resolved),
        "unresolved": int(incidents["status"].isin(BACKLOG_STATUSES).sum()),
        "p1": int(incidents["severity"].eq("P1").sum()),
        "mttr_hours": mttr,
    }


def daily_trend(incidents: pd.DataFrame) -> dict[str, int]:
    """Count incident creations on each represented UTC date.

    Args:
        incidents: Selected, validated incidents.

    Returns:
        ISO date strings in chronological order mapped to counts. Omitting
        absent dates avoids inventing a reporting window for sparse uploads.
    """
    counts = incidents["created_at"].dt.date.value_counts().sort_index()
    return {day.isoformat(): int(count) for day, count in counts.items()}


def count_by_severity(incidents: pd.DataFrame) -> dict[str, int]:
    """Count all selected incidents by priority.

    Args:
        incidents: Selected, validated incidents.

    Returns:
        P1 through P4 in priority order, including zero counts.
    """
    counts = incidents["severity"].value_counts()
    return {level: int(counts.get(level, 0)) for level in ("P1", "P2", "P3", "P4")}


def service_metrics(incidents: pd.DataFrame) -> dict[str, dict[str, int]]:
    """Measure service volume and remaining backlog at the dataset snapshot.

    Args:
        incidents: Selected, validated incidents.

    Returns:
        Total and unresolved counts keyed by service name in alphabetical order.
    """
    # Grouping the Boolean mask lets sum count only True entries in each group.
    backlog = incidents["status"].isin(BACKLOG_STATUSES)
    groups = backlog.groupby(incidents["service"]).agg(["size", "sum"])
    return {
        service: {"total": int(total), "backlog": int(unresolved)}
        for service, total, unresolved in groups.itertuples(name=None)
    }


def recurring_incidents(incidents: pd.DataFrame) -> list[dict[str, str | int | list[str]]]:
    """Find repeated symptoms with supporting records for local inspection.

    Args:
        incidents: Selected, validated incidents.

    Returns:
        Exact service and title matches with at least two incidents, their
        counts and sorted IDs. Groups are ordered by service then title.
        Matching symptoms alone cannot establish a shared root cause.
    """
    groups = incidents.groupby(["service", "title"], sort=True)["incident_id"]
    return [
        {
            "service": service,
            "title": title,
            "count": len(ids),
            "incident_ids": sorted(ids),
        }
        for (service, title), ids in groups
        if len(ids) >= 2
    ]


def analytics_summary(incidents: pd.DataFrame) -> dict[str, object]:
    """Build aggregate evidence for a single selection.

    Args:
        incidents: The same validated selection used for local views.

    Returns:
        JSON-compatible metrics without titles, record IDs or incident text.
        Callers must still approve service labels and metrics before external use.
    """
    # Count groups directly so summary generation never gathers evidence IDs.
    sizes = incidents.groupby(["service", "title"]).size()
    repeated = sizes[sizes >= 2]
    return {
        "kpis": calculate_kpis(incidents),
        "daily_trend": daily_trend(incidents),
        "severity": count_by_severity(incidents),
        "services": service_metrics(incidents),
        "recurrence": {"groups": len(repeated), "incidents": int(repeated.sum())},
    }
