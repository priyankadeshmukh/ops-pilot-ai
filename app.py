"""Run local analytics, synthetic troubleshooting and incident investigation."""

from datetime import date
from hashlib import sha256
from io import BytesIO
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src.analytics import (
    calculate_kpis,
    count_by_severity,
    daily_trend,
    filter_incidents,
    recurring_incidents,
    service_metrics,
)
from src.data_loader import DEFAULT_SNAPSHOT, IncidentValidationError, load_incidents

UPLOAD_MB = 5
SEVERITY_COLORS = {"P1": "#D74352", "P2": "#EB882B", "P3": "#3478CF", "P4": "#279B91"}
BLUE = "#3478CF"
AMBER = "#EB882B"


def choose_dataset() -> tuple[pd.DataFrame, date, str]:
    """Validate the sidebar source before displaying any incident data.

    Returns:
        Records, inclusive UTC snapshot and a source key for widget isolation.

    Raises:
        IncidentValidationError: If the source exceeds the limit or fails validation.
    """
    st.header(":material/monitoring: OpsPilot AI")
    source = st.radio("Dataset", ["Synthetic sample", "Upload CSV"], horizontal=True)
    st.caption("Use only synthetic or approved non-confidential data.")
    if source == "Synthetic sample":
        return load_incidents(), DEFAULT_SNAPSHOT, "sample"

    upload = st.file_uploader("Incident CSV", type="csv", max_upload_size=UPLOAD_MB)
    if upload is None:
        st.info("Choose a UTF-8 CSV with the 12 incident columns.")
        st.stop()
    # Check the actual byte count before passing the stream to the parser.
    if upload.size > UPLOAD_MB * 1024 * 1024:
        raise IncidentValidationError("Choose a CSV of 5 MB or less.")

    # A replacement upload must have its own explicit snapshot selection.
    snapshot = st.date_input(
        "Snapshot date (UTC)", value=None, key=f"snapshot-{upload.file_id}",
        min_value=date.min, max_value=date.max, format="YYYY-MM-DD",
    )
    if snapshot is None:
        st.info("Select the last UTC day covered by this file.")
        st.stop()
    # Streamlit reruns this script on interaction. Always read from byte zero.
    frame = load_incidents(BytesIO(upload.getvalue()), snapshot_date=snapshot)
    return frame, snapshot, f"{upload.file_id}-{snapshot}"


def select_records(
    frame: pd.DataFrame, snapshot: date, source: str
) -> tuple[pd.DataFrame, date, date]:
    """Build one selection for the entire dashboard.

    Args:
        frame: Validated records before applying filters.
        snapshot: Last selectable UTC date.
        source: Dataset-specific key to prevent stale selections.

    Returns:
        Filtered records and both inclusive creation dates.
    """
    st.divider()
    st.subheader("Filters")
    if st.button("Reset filters", icon=":material/restart_alt:", width="stretch"):
        st.session_state.filter_version = st.session_state.get("filter_version", 0) + 1
    prefix = f"{source}-{st.session_state.get('filter_version', 0)}"
    first = frame["created_at"].min().date()
    last = frame["created_at"].max().date()
    dates = st.date_input(
        "Created between (UTC)", (first, last), min_value=first, max_value=snapshot,
        format="YYYY-MM-DD", key=f"{prefix}-dates",
    )
    selections = {}
    for field, label in (
        ("severity", "Severity"), ("service", "Service"),
        ("status", "Status"), ("assigned_team", "Assigned team"),
    ):
        selected = st.multiselect(
            label, sorted(frame[field].unique()), placeholder="All",
            key=f"{prefix}-{field}",
        )
        # The analytics API treats an empty collection as matching no records.
        selections[field] = selected or None

    if len(dates) != 2:
        st.info("Choose both dates to apply the range.")
        st.stop()
    start, end = dates
    filtered = filter_incidents(frame, start_date=start, end_date=end, **selections)
    return filtered, start, end


def show_metrics(records: pd.DataFrame) -> None:
    """Display snapshot counts and resolution measures.

    Args:
        records: Shared filtered incidents, possibly empty.
    """
    kpis = calculate_kpis(records)
    total, resolved, hours = kpis["total"], kpis["resolved"], kpis["mttr_hours"]
    rate = f"{resolved / total:.1%}" if total else "Unavailable"
    metrics = [
        ("Total incidents", total), ("Unresolved backlog", kpis["unresolved"]),
        ("P1 critical", kpis["p1"]), ("Resolution rate", rate),
        ("Open", kpis["open"]), ("In progress", kpis["in_progress"]),
        ("Resolved", resolved), ("MTTR", f"{hours:.1f} h" if hours is not None else "Unavailable"),
    ]
    for row in (metrics[:4], metrics[4:]):
        for column, (label, value) in zip(st.columns(4), row):
            column.metric(label, value, border=True)
    st.caption(
        "Backlog counts Open and In Progress incidents at the snapshot. "
        "MTTR is the mean time from creation to resolution for resolved incidents only."
    )


def plot(figure: go.Figure, height: int = 265) -> None:
    """Apply consistent chart sizing and keep hover and zoom available.

    Args:
        figure: Plotly chart for the current selection.
        height: Chart height in pixels.
    """
    figure.update_layout(height=height, margin=dict(l=8, r=15, t=12, b=8))
    st.plotly_chart(figure, width="stretch", config={"displaylogo": False})


def show_trends(records: pd.DataFrame, start: date, end: date) -> None:
    """Show incident creation volume and severity side by side.

    Args:
        records: Selected incidents.
        start: First UTC date to chart.
        end: Last UTC date to chart.
    """
    trend, severity = st.columns([2, 1])
    with trend.container(border=True):
        st.subheader("Daily incidents")
        counts = daily_trend(records)
        # Only the UI knows the requested window, including empty edge dates.
        days = pd.date_range(start, end, freq="D").strftime("%Y-%m-%d").tolist()
        figure = go.Figure(go.Scatter(
            x=days, y=[counts.get(day, 0) for day in days],
            mode="lines+markers" if len(days) <= 31 else "lines",
            line=dict(color=BLUE, width=2.5), fill="tozeroy",
            fillcolor="rgba(52,120,207,0.10)",
            hovertemplate="%{x|%d %b %Y} · %{y} incidents<extra></extra>",
        ))
        figure.update_xaxes(
            type="date", tickformat="%d %b" if start.year == end.year else "%b %Y",
            dtick=86400000 if len(days) < 8 else None,
        )
        if len(days) == 1:
            figure.update_xaxes(tickmode="array", tickvals=days)
        # Avoid fractional tick marks when a narrow selection peaks at one.
        figure.update_yaxes(rangemode="tozero", dtick=1 if max(counts.values()) <= 6 else None)
        plot(figure)

    with severity.container(border=True):
        st.subheader("Severity")
        levels = count_by_severity(records)
        figure = go.Figure(go.Bar(
            x=list(levels), y=list(levels.values()),
            marker_color=[SEVERITY_COLORS[level] for level in levels],
            text=list(levels.values()), textposition="outside", cliponaxis=False,
            hovertemplate="%{x} · %{y} incidents<extra></extra>",
        ))
        figure.update_yaxes(visible=False, range=[0, max(levels.values()) * 1.2])
        plot(figure)


def show_services(records: pd.DataFrame) -> None:
    """Compare service totals and the unresolved subset without stacking them.

    Args:
        records: Selected incidents.
    """
    with st.container(border=True):
        st.subheader("Service workload")
        metrics = service_metrics(records)
        names = sorted(metrics, key=lambda name: metrics[name]["total"], reverse=True)
        # Page long service lists so labels remain readable on large uploads.
        if len(names) > 12:
            page = st.selectbox("Service page", range(1, (len(names) + 11) // 12 + 1))
            names = names[(page - 1) * 12:page * 12]
        figure = go.Figure()
        for field, label, color in (("total", "Total incidents", BLUE), ("backlog", "Backlog", AMBER)):
            values = [metrics[name][field] for name in names]
            figure.add_bar(
                name=label, y=names, x=values, orientation="h", marker_color=color,
                text=values, textposition="outside", cliponaxis=False,
                hovertemplate="%{y} · %{x}<extra>" + label + "</extra>",
            )
        figure.update_layout(barmode="group", legend=dict(orientation="h", y=1.02, yanchor="bottom"))
        figure.update_yaxes(type="category", autorange="reversed")
        figure.update_xaxes(visible=False, range=[0, metrics[names[0]]["total"] * 1.12])
        plot(figure, height=95 + 52 * len(names))


def show_records(records: pd.DataFrame, source: str) -> None:
    """Present supporting IDs and a selectable table for local inspection.

    Args:
        records: Selected incidents in their original order.
        source: Dataset key separating selections across uploads.
    """
    # Streamlit keeps selected row positions across reruns. A different set of
    # source indices must start with fresh table state, even at the same size.
    selection_key = sha256(records.index.to_numpy().tobytes()).hexdigest()
    st.subheader("Recurring incidents")
    groups = recurring_incidents(records)
    represented = sum(group["count"] for group in groups)
    st.caption(
        f"{len(groups):,} matching recurring issue {'group' if len(groups) == 1 else 'groups'}"
        f"  ·  {represented:,} incidents represented"
    )
    if groups:
        st.caption("Same service and title reported at least twice. Select one row to view details.")
        summary = pd.DataFrame(groups).sort_values("count", ascending=False, kind="stable")
        event = st.dataframe(
            summary[["service", "title", "count"]], hide_index=True,
            column_config={"service": "Service", "title": "Title", "count": "Incidents"},
            height=min(320, 38 + 35 * len(groups)), on_select="rerun", selection_mode="single-row",
            key=f"groups-{source}-{selection_key}",
        )
        if event.selection.rows:
            ids = summary.iloc[event.selection.rows[0]]["incident_ids"]
            st.text(", ".join(ids))
    else:
        st.caption("No service and title combination appears twice in this selection.")

    st.subheader("Incident explorer")
    st.caption(f"{len(records):,} matching {'incident' if len(records) == 1 else 'incidents'}")
    if records.empty:
        return
    st.caption("Select one row to view details. All timestamps are UTC.")
    table = records.sort_values("created_at", ascending=False, kind="stable")
    columns = ["incident_id", "title", "service", "severity", "status", "assigned_team", "created_at"]
    event = st.dataframe(
        table[columns], hide_index=True, height=min(390, 38 + 35 * len(table)),
        column_config={field: field.replace("_", " ").capitalize() for field in columns}
        | {"incident_id": "Incident ID", "created_at": st.column_config.DatetimeColumn(
            "Created (UTC)", format="YYYY-MM-DD HH:mm:ss", timezone="UTC")},
        on_select="rerun", selection_mode="single-row", key=f"records-{source}-{selection_key}",
    )
    if event.selection.rows:
        # Selection positions refer to the supplied table, not its original CSV index.
        incident = table.iloc[event.selection.rows[0]]
        with st.container(border=True):
            st.markdown("**Incident details**")
            for field, value in incident.items():
                display = value.isoformat() if isinstance(value, pd.Timestamp) else value
                if pd.isna(value) or value == "":
                    display = "—"
                # Plain text keeps uploaded descriptions from rendering as Markdown.
                st.text(f"{field.replace('_', ' ').capitalize()}  ·  {display}")


def show_dashboard() -> None:
    """Render Week 1 analytics using only the local dataset and sidebar filters."""
    st.title("OpsPilot AI — Incident Analytics")
    st.caption("Explore incident trends, service workload, recurring failures and operational backlog.")
    try:
        with st.sidebar:
            frame, snapshot, source = choose_dataset()
            records, start, end = select_records(frame, snapshot, source)
    except IncidentValidationError as error:
        st.error("Unable to load incidents. Check the CSV and snapshot date.")
        st.text(str(error))
        return

    label = "Synthetic sample" if source == "sample" else "Uploaded CSV"
    st.caption(
        f":blue-badge[{label}]  ·  Snapshot {snapshot:%d %b %Y} UTC  ·  "
        f"Showing {len(records):,} of {len(frame):,} incidents"
    )
    try:
        show_metrics(records)
    except (OverflowError, pd.errors.OutOfBoundsDatetime):
        st.error("The selected timestamps exceed the supported duration range. Check the incident dates.")
        return
    if records.empty:
        st.info("No incidents match these filters. Widen the date range or reset the filters.")
    else:
        show_trends(records, start, end)
        show_services(records)
    show_records(records, source)


def main() -> None:
    """Keep chat independent of CSV selection and optional provider availability."""
    st.set_page_config(page_title="OpsPilot AI | Incidents", page_icon=":material/monitoring:", layout="wide")
    st.html(Path(__file__).with_name("src") / "demo.css")
    dashboard, chat, investigation = st.tabs(
        ["Incident analytics", "Troubleshooting chat", "Incident Investigation"], key="ops_navigation"
    )
    # Render both independent tabs first so an unfinished upload's st.stop() only affects analytics.
    with chat:
        from src.chat_ui import show_chat

        show_chat()
    with investigation:
        from src.investigation_ui import show_investigation

        show_investigation()
    with dashboard:
        show_dashboard()


if __name__ == "__main__":
    main()
