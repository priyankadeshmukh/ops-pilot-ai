"""Exercise incident ingestion with the bundled CSV and in-memory uploads.

Handwritten upload records keep validation tests independent of the generator
and deliberately use dates and services outside the sample.
"""

import csv
from datetime import date
from io import BytesIO, StringIO

import pandas as pd
import pytest

from src.data_loader import IncidentValidationError, load_incidents

SNAPSHOT = date(2030, 1, 1)
INCIDENT = {
    "incident_id": "0007", "title": "NA", "description": "Delay,\nthen timeout",
    "service": "Other", "category": "Delivery", "severity": "P2", "status": "Resolved",
    "created_at": "2020-01-01T00:00:00Z", "resolved_at": "2030-01-01T23:59:59.999999999Z",
    "assigned_team": " Team ", "root_cause": "Queue full", "resolution_notes": "Drained queue",
}


def upload(*records: dict[str, str]) -> StringIO:
    """Build an upload with the same quoting rules as a CSV file.

    Args:
        *records: One or more incident dictionaries. The first sets the header.

    Returns:
        An in-memory text stream positioned at the start of the CSV.

    Raises:
        IndexError: If no records are supplied.
        ValueError: If a later record introduces a field absent from the header.
    """
    stream = StringIO()
    writer = csv.DictWriter(stream, fieldnames=list(records[0]))
    writer.writeheader()
    writer.writerows(records)
    stream.seek(0)
    return stream


def test_default_snapshot() -> None:
    """Verify sample dimensions, unique IDs, unresolved count and fixed cutoff."""
    frame = load_incidents()
    assert frame.shape == (200, 12)
    assert frame["incident_id"].is_unique
    assert frame["resolved_at"].isna().sum() == 40
    with pytest.raises(IncidentValidationError, match="fixed"):
        load_incidents(snapshot_date=SNAPSHOT)


def test_upload_preserves_text_and_extra_fields() -> None:
    """Check that only timestamps change type in a UTF-8 upload with a BOM."""
    record = dict(INCIDENT, extra="null")
    data = BytesIO(upload(record).getvalue().encode("utf-8-sig"))
    frame = load_incidents(data, snapshot_date=SNAPSHOT)
    for field, value in record.items():
        if field in ("created_at", "resolved_at"):
            assert frame.at[0, field] == pd.Timestamp(value)
        else:
            assert frame.at[0, field] == value


@pytest.mark.parametrize("status", ["Open", "In Progress"])
def test_unresolved_with_known_cause(status: str) -> None:
    """Allow diagnosis before recovery for both unresolved statuses.

    Args:
        status: Unresolved state supplied by pytest for this case.
    """
    record = dict(INCIDENT, status=status, resolved_at="", resolution_notes="",
                  created_at="2030-01-01T23:59:59+00:00")
    frame = load_incidents(upload(record), snapshot_date=SNAPSHOT)
    assert pd.isna(frame.at[0, "resolved_at"])
    assert frame.at[0, "root_cause"] == record["root_cause"]


def test_upload_requires_snapshot() -> None:
    """Prevent uploads from silently inheriting the sample's snapshot date."""
    with pytest.raises(IncidentValidationError, match="snapshot_date"):
        load_incidents(upload(INCIDENT))


# Iterating a dictionary yields its keys. Pytest creates one case per column
# for each of the two checks below, separating missing headers from blank cells.
@pytest.mark.parametrize("field", INCIDENT)
def test_missing_column(field: str) -> None:
    """Identify the missing column in the header error.

    Args:
        field: Column removed from the upload.
    """
    record = INCIDENT.copy()
    del record[field]
    with pytest.raises(IncidentValidationError, match=f"Row 1: missing columns: {field}"):
        load_incidents(upload(record), snapshot_date=SNAPSHOT)


@pytest.mark.parametrize("field", INCIDENT)
def test_required_for_resolved(field: str) -> None:
    """Reject whitespace-only values in every field of a resolved incident.

    Args:
        field: Column whose value is replaced with spaces.
    """
    with pytest.raises(IncidentValidationError, match=f"Row 2, {field}: required"):
        load_incidents(upload({**INCIDENT, field: "  "}), snapshot_date=SNAPSHOT)


@pytest.mark.parametrize(("field", "value"), [
    ("severity", "P5"), ("status", "closed"),
    ("created_at", "2029-02-29T00:00:00Z"),
    ("created_at", "2029-01-01T00:00:00"),
    ("created_at", "2029-01-01T01:00:00+01:00"),
    ("created_at", "2030-01-02T00:00:00Z"),
    ("resolved_at", "tomorrow"),
    ("resolved_at", INCIDENT["created_at"]),
    ("resolved_at", "2019-12-31T23:59:59Z"),
    ("resolved_at", "2030-01-02T00:00:00Z"),
])
def test_invalid_field_rejects_entire_file(field: str, value: str) -> None:
    """Reject an invalid second record and locate the offending cell.

    Args:
        field: Severity, status or timestamp column under test.
        value: Input violating an allowed value, UTC format or lifecycle rule.
    """
    # ** copies the mapping into a new dictionary. Later entries override
    # individual keys without changing the shared first record.
    second = {**INCIDENT, "incident_id": "8", field: value}
    with pytest.raises(IncidentValidationError, match=f"Row 3, {field}:"):
        load_incidents(upload(INCIDENT, second), snapshot_date=SNAPSHOT)


def test_reports_all_duplicates_and_unresolved_errors() -> None:
    """Report both duplicate IDs and conflicting resolution fields together."""
    with pytest.raises(IncidentValidationError) as error:
        load_incidents(upload(INCIDENT, dict(INCIDENT, status="Open")), snapshot_date=SNAPSHOT)
    for issue in ("Row 2, incident_id", "Row 3, incident_id",
                  "Row 3, resolved_at", "Row 3, resolution_notes"):
        assert issue in str(error.value)


HEADER = ",".join(INCIDENT) + "\n"


@pytest.mark.parametrize(("content", "message"), [
    ("", "empty CSV"), (HEADER, "no incidents"),
    (HEADER + "a,b", "Row 2"), (HEADER + "," * 12, "Row 2"),
    (HEADER + '"unclosed', "Row 2: malformed CSV"),
    (HEADER + "\n", "Row 2"), ("title," + HEADER, "unique"),
])
def test_invalid_csv(content: str, message: str) -> None:
    """Check diagnostics for empty files, bad headers and malformed records.

    Args:
        content: Invalid CSV text for this case.
        message: Pattern expected in the validation error.
    """
    with pytest.raises(IncidentValidationError, match=message):
        load_incidents(StringIO(content), snapshot_date=SNAPSHOT)


def test_invalid_encoding() -> None:
    """Ensure undecodable bytes produce an actionable UTF-8 error."""
    with pytest.raises(IncidentValidationError, match="UTF-8"):
        load_incidents(BytesIO(b"\xff"), snapshot_date=SNAPSHOT)
