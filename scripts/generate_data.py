"""Build the reproducible, fictional OpsPilot snapshot offline with Python 3.11.

Call generate() to inspect rows in memory. Running this script replaces the
sample CSV, so application code can load the file without regenerating it.
"""

import csv
import random
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

OUTPUT = Path(__file__).resolve().parents[1] / "data" / "incidents.csv"
SEED = 20261213
RESOLVED_COUNT = 160
DAYS = 90
END = datetime(2026, 12, 14, tzinfo=UTC)  # Exclusive snapshot boundary
START = END - timedelta(days=DAYS)


@dataclass(frozen=True)
class Pattern:
    """Keep the symptoms, ownership and remedy of a recurring issue together.

    Like a Java record, this frozen dataclass supplies a constructor and
    value equality and prevents ordinary reassignment of its fields.

    Attributes:
        service: Fictional service affected by the issue.
        category: Issue type used to group incidents.
        team: Team responsible for the service.
        title: Short label shared by repeat occurrences.
        symptom: User-visible problem before adding impact details.
        cause: Diagnosis supplied for resolved incidents.
        fix: Recovery action supplied for resolved incidents.
    """

    service: str
    category: str
    team: str
    title: str
    symptom: str
    cause: str
    fix: str


PATTERNS = (
    Pattern(
        "Lumen Gate", "Identity", "Access Operations", "Sign-in loop",
        "Users return to the login page after successful authentication.",
        "A stale signing key remained in the gateway cache.",
        "Refreshed the key cache and verified new sessions.",
    ),
    Pattern(
        "Lumen Gate", "Performance", "Access Operations", "Slow token refresh",
        "Session renewals exceed the client timeout.",
        "Directory lookups exhausted the connection pool.",
        "Recycled idle connections and confirmed normal renewal latency.",
    ),
    Pattern(
        "Quill Desk", "Messaging", "Collaboration", "Delayed notifications",
        "Ticket updates appear in the portal before email alerts arrive.",
        "A bulk digest job saturated the delivery queue.",
        "Paused the digest job and verified the alert backlog cleared.",
    ),
    Pattern(
        "Quill Desk", "Search", "Collaboration", "Missing search results",
        "Recently updated tickets are missing from keyword searches.",
        "The index worker stopped after a malformed attachment.",
        "Isolated the attachment and replayed pending index updates.",
    ),
    Pattern(
        "Ember Vault", "Storage", "Storage Operations", "Upload failures",
        "File uploads fail while existing files remain readable.",
        "Abandoned multipart uploads consumed staging space.",
        "Purged expired parts and tested a new upload.",
    ),
    Pattern(
        "Ember Vault", "Backup", "Storage Operations", "Snapshot job stalled",
        "The scheduled backup has stopped reporting progress.",
        "An interrupted run left a stale snapshot lock.",
        "Cleared the orphaned lock and verified the replacement snapshot.",
    ),
    Pattern(
        "Reed Ledger", "Database", "Data Operations", "Posting timeouts",
        "Expense submissions time out while saving ledger entries.",
        "A reconciliation query held a write lock.",
        "Stopped the blocking query and reconciled pending entries.",
    ),
    Pattern(
        "Reed Ledger", "Integration", "Data Operations", "Export rejected",
        "The reporting feed rejects the latest expense batch.",
        "An optional currency field was missing from the export mapping.",
        "Corrected the mapping and replayed the failed batch.",
    ),
    Pattern(
        "Drift Relay", "Network", "Network Operations", "Intermittent disconnects",
        "Remote sessions drop during sustained transfers.",
        "A tunnel size mismatch caused packet loss.",
        "Aligned tunnel settings and verified a sustained transfer.",
    ),
    Pattern(
        "Drift Relay", "Network", "Network Operations", "Internal lookup failures",
        "Clients cannot resolve internal portal names.",
        "A resolver retained obsolete forwarding rules.",
        "Reloaded the forwarding rules and checked portal lookups.",
    ),
)

# Impact and estimated minutes to recovery. Higher impact gets faster response.
IMPACT = {
    "P1": ("All regions affected, with no workaround.", 20, 360),
    "P2": ("Multiple teams blocked in {region}.", 60, 1440),
    "P3": ("One team affected in {region}, with a workaround.", 120, 5760),
    "P4": ("Single user report in {region}, with limited impact.", 240, 14400),
}


def timestamp(value: datetime) -> str:
    """Format a UTC instant for the sample CSV.

    Args:
        value: Timezone-aware datetime already in UTC.

    Returns:
        ISO 8601 text with the UTC offset written as Z.
    """
    return value.isoformat().replace("+00:00", "Z")


# Status, severity, count, minimum and maximum age in hours at the cutoff.
BACKLOG = (
    ("In Progress", "P1", 1, 1, 5),
    ("In Progress", "P2", 5, 3, 48),
    ("In Progress", "P3", 10, 12, 240),
    ("In Progress", "P4", 5, 24, 336),
    ("In Progress", "P3", 2, 360, 720),
    ("In Progress", "P4", 2, 720, 1440),
    ("Open", "P1", 1, 0, 1),
    ("Open", "P2", 2, 0, 6),
    ("Open", "P3", 6, 1, 72),
    ("Open", "P4", 4, 6, 168),
    ("Open", "P4", 2, 360, 840),
)


def schedule(rng: random.Random) -> list[tuple[datetime, str, str]]:
    """Schedule the fixed backlog first so resolved reports can fill date gaps.

    Args:
        rng: Random generator whose state advances with each sample.

    Returns:
        Tuples of UTC creation time, status and severity in chronological order.
    """
    reports = []
    for status, severity, count, youngest, oldest in BACKLOG:
        for _ in range(count):
            # randint includes both ends. Excluding the lower bound keeps
            # zero-age reports out and prevents adjacent age bands overlapping.
            age = rng.randint(youngest * 3600 + 1, oldest * 3600)
            reports.append((END - timedelta(seconds=age), status, severity))

    # A set comprehension collapses repeated dates into distinct day offsets.
    # The underscores discard status and severity during tuple unpacking.
    covered = {(created - START).days for created, _, _ in reports}
    days = [day for day in range(DAYS) if day not in covered]
    # Sampling with replacement allows busy days while preserving full coverage.
    days.extend(rng.choices(range(DAYS), k=RESOLVED_COUNT - len(days)))
    for day in days:
        severity = rng.choices(list(IMPACT), weights=(5, 20, 45, 30))[0]
        # Leave enough time for the minimum recovery on the last day.
        available = 86400 - (IMPACT[severity][1] * 60 if day == DAYS - 1 else 0)
        created = START + timedelta(days=day, seconds=rng.randrange(available))
        reports.append((created, "Resolved", severity))
    return sorted(reports)


def generate() -> list[dict[str, str]]:
    """Build the sample incidents without writing to disk.

    Returns:
        CSV-ready dictionaries in creation order with stable, one-based IDs.
    """
    # A fresh local generator isolates the sample from other uses of random.
    rng = random.Random(SEED)
    rows = []
    for number, (created, status, severity) in enumerate(schedule(rng), start=1):
        pattern = rng.choice(PATTERNS)
        impact, low, high = IMPACT[severity]
        region = rng.choice(("North", "South", "East", "West"))
        resolved = status == "Resolved"
        resolved_at = ""
        if resolved:
            # Reserve one second for the exclusive cutoff. Floor division of
            # two timedeltas gives the number of whole recovery minutes left.
            available = (END - created - timedelta(seconds=1)) // timedelta(minutes=1)
            duration = rng.randint(low, min(high, available))
            resolved_at = timestamp(created + timedelta(minutes=duration))

        rows.append({
            "incident_id": f"INC-2026-{number:04d}",
            "title": pattern.title,
            "description": f"{pattern.symptom} {impact.format(region=region)}",
            "service": pattern.service,
            "category": pattern.category,
            "severity": severity,
            "status": status,
            "created_at": timestamp(created),
            "resolved_at": resolved_at,
            "assigned_team": pattern.team,
            "root_cause": pattern.cause if resolved else "",
            "resolution_notes": pattern.fix if resolved else "",
        })
    return rows


def main() -> None:
    """Replace the sample CSV and print its location and incident count.

    Raises:
        OSError: If the output directory or file cannot be created or written.
    """
    rows = generate()
    OUTPUT.parent.mkdir(exist_ok=True)
    # Like Java's try-with-resources, with closes the file even on failure.
    # newline="" lets the CSV writer control line endings across platforms.
    with OUTPUT.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote {len(rows)} incidents to {OUTPUT}")


if __name__ == "__main__":
    main()
