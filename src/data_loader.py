"""Validate incident CSVs and expose UTC timestamps to downstream consumers.

The sample and uploads share a schema and lifecycle rules. Sample counts,
service names and reporting windows are properties of the generator alone.
"""

import csv
from datetime import date, datetime
from io import StringIO
from pathlib import Path
from typing import BinaryIO, TextIO

import pandas as pd

DEFAULT_CSV = Path(__file__).resolve().parents[1] / "data" / "incidents.csv"
DEFAULT_SNAPSHOT = date(2026, 12, 13)
MANDATORY = (
    "incident_id", "title", "description", "service", "category",
    "severity", "status", "created_at", "assigned_team",
)
RESOLUTION_FIELDS = ("resolved_at", "root_cause", "resolution_notes")
REQUIRED_COLUMNS = MANDATORY + RESOLUTION_FIELDS
ALLOWED = {
    "severity": ("P1", "P2", "P3", "P4"),
    "status": ("Open", "In Progress", "Resolved"),
}
UTC_TIMESTAMP = (
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}"
    r"(?:\.[0-9]{1,9})?(?:Z|\+00:00)"
)


class IncidentValidationError(ValueError):
    """Signal a correctable input problem to callers of load_incidents.

    Field errors use logical CSV record numbers, with the header at row 1.
    A quoted multiline description therefore counts as part of one record.
    """


def _read_csv(content: bytes | str) -> pd.DataFrame:
    """Check CSV structure before pandas can infer an index or pad short rows.

    Args:
        content: UTF-8 bytes or decoded CSV text, optionally with a byte order mark.

    Returns:
        A string-valued DataFrame retaining column order and extra fields.

    Raises:
        IncidentValidationError: If decoding fails, headers are invalid, records
            are missing or malformed, or a record width differs from the header.
    """
    try:
        text = content.decode("utf-8") if isinstance(content, bytes) else content
    except UnicodeDecodeError:
        raise IncidentValidationError("CSV must be encoded as UTF-8.") from None

    stream = StringIO(text.removeprefix("\ufeff"), newline="")
    reader = csv.reader(stream, strict=True)
    row = 1
    try:
        header = next(reader, None)
        if not header:
            raise IncidentValidationError("Row 1: empty CSV or missing header.")
        if any(not name.strip() for name in header) or len(set(header)) != len(header):
            raise IncidentValidationError("Row 1: column names must be nonempty and unique.")
        missing = [field for field in REQUIRED_COLUMNS if field not in header]
        if missing:
            raise IncidentValidationError(f"Row 1: missing columns: {', '.join(missing)}.")

        row = 2
        for record in reader:
            if len(record) != len(header):
                raise IncidentValidationError(
                    f"Row {row}: expected {len(header)} fields, found {len(record)}."
                )
            row += 1
        if row == 2:
            raise IncidentValidationError("CSV contains a header but no incidents.")
    except csv.Error as error:
        raise IncidentValidationError(f"Row {row}: malformed CSV: {error}.") from None

    # Rewind the in-memory stream for pandas. String values and disabled NA
    # detection preserve identifiers like "0007" and literal text like "NA".
    stream.seek(0)
    return pd.read_csv(
        stream, engine="python", dtype=str, na_filter=False, skip_blank_lines=False
    )


def _validate(frame: pd.DataFrame, snapshot: date) -> None:
    """Validate all records and convert both timestamp columns in place.

    Args:
        frame: Private working DataFrame from _read_csv with a zero-based index.
        snapshot: Last UTC calendar date included in the dataset.

    Raises:
        IncidentValidationError: If any fields fail validation. The exception
            collects all field errors so the caller can fix them in one pass.
    """
    errors: list[str] = []

    def report(mask: pd.Series, field: str, message: str) -> None:
        """Append failures to the enclosing function's error list.

        Args:
            mask: Boolean Series selecting rows that violate the rule.
            field: Column to correct.
            message: Explanation shared by all selected rows.
        """
        # Index 0 is CSV record 2 because the header occupies record 1.
        errors.extend(f"Row {index + 2}, {field}: {message}." for index in frame.index[mask])

    resolved = frame["status"].eq("Resolved")
    unresolved = frame["status"].isin(("Open", "In Progress"))
    for field in MANDATORY:
        # Strip only for the blank check so valid text retains its spacing.
        report(frame[field].str.strip().eq(""), field, "required")
    # Pandas & combines conditions element by element across the rows.
    for field in RESOLUTION_FIELDS:
        report(resolved & frame[field].str.strip().eq(""), field, "required for Resolved")
    # Diagnosis can precede recovery, so unresolved rows may have a known cause.
    for field in ("resolved_at", "resolution_notes"):
        report(unresolved & frame[field].ne(""), field, "must be blank for unresolved incidents")

    # keep=False flags every occurrence, including the first conflicting ID.
    report(frame["incident_id"].duplicated(keep=False), "incident_id", "duplicate ID")
    for field, choices in ALLOWED.items():
        report(~frame[field].isin(choices), field, f"expected one of {', '.join(choices)}")

    # The next midnight excludes future events without rounding away fractions
    # of a second on the snapshot day.
    cutoff = pd.Timestamp(snapshot, tz="UTC") + pd.Timedelta(days=1)
    for field in ("created_at", "resolved_at"):
        raw = frame[field]
        # Coercion marks parse failures as NaT so validation can continue.
        # Check the original spelling too, since utc=True can convert offsets
        # or supply a timezone when the source omitted one.
        parsed = pd.to_datetime(raw, format="ISO8601", utc=True, errors="coerce")
        invalid = ~raw.str.fullmatch(UTC_TIMESTAMP) | parsed.isna()
        report(raw.ne("") & invalid, field, "expected ISO 8601 UTC, e.g. 2026-12-13T12:00:00Z")
        report(parsed >= cutoff, field, f"after UTC snapshot {snapshot}")
        frame[field] = parsed

    report(
        resolved & (frame["resolved_at"] <= frame["created_at"]),
        "resolved_at",
        "must be later than created_at",
    )
    if errors:
        raise IncidentValidationError("\n".join(errors))


def load_incidents(
    uploaded_file: BinaryIO | TextIO | None = None, *, snapshot_date: date | None = None
) -> pd.DataFrame:
    """Load a complete, validated incident snapshot.

    Week 1 permits only synthetic or approved non-confidential data.
    Validation cannot determine confidentiality.

    Args:
        uploaded_file: Binary or text stream read from its current position.
            Omit it to use the bundled CSV.
        snapshot_date: Inclusive UTC calendar date required for uploads.
            The bundled CSV uses December 13, 2026. The * in the signature
            makes this argument keyword-only.

    Returns:
        Incidents in input order with UTC-aware timestamp columns. A blank
        resolution time becomes NaT, the pandas missing timestamp marker.

    Raises:
        IncidentValidationError: If the snapshot choice is invalid, the file
            cannot be read or any structural or field validation fails.
    """
    if uploaded_file is None:
        if snapshot_date is not None and snapshot_date != DEFAULT_SNAPSHOT:
            raise IncidentValidationError(f"Default CSV snapshot_date is fixed at {DEFAULT_SNAPSHOT}.")
        snapshot_date = DEFAULT_SNAPSHOT
    # datetime subclasses date, so the first check alone would admit times
    # that shift the cutoff away from midnight.
    elif not isinstance(snapshot_date, date) or isinstance(snapshot_date, datetime):
        raise IncidentValidationError("Provide snapshot_date as a UTC calendar date for uploads.")

    try:
        content = DEFAULT_CSV.read_bytes() if uploaded_file is None else uploaded_file.read()
    except (OSError, ValueError):
        raise IncidentValidationError("Cannot read the CSV. Check the file and UTF-8 encoding.") from None
    frame = _read_csv(content)
    _validate(frame, snapshot_date)
    return frame
