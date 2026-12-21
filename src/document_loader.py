"""Discover and validate knowledge documents without altering source evidence."""

import hashlib
import logging
import re
import stat
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from datetime import date, time
from pathlib import Path
from typing import Literal, Protocol
from uuid import uuid4

import yaml

ROOT = Path(__file__).resolve().parents[1] / "data" / "knowledge_base"
FOLDERS = {"runbooks": "runbook", "postmortems": "postmortem",
           "troubleshooting": "troubleshooting"}
LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class Source:
    """Original bytes and stable connector-relative path for one source."""

    source_path: str
    document_type: str
    raw_bytes: bytes = field(repr=False)


@dataclass(frozen=True)
class Finding:
    """A diagnostic tied to a source path and optionally a metadata field.

    Attributes:
        code: Stable diagnostic identifier safe to log.
        message: Actionable, fixed text without source values or exception details.
        severity: Errors block acceptance. Warnings retain the record.
    """

    source_path: str
    code: str
    message: str
    field: str | None = None
    severity: Literal["error", "warning"] = "error"
    document_id: str | None = None


class SourceConnector(Protocol):
    """Structural interface for connectors, independent of parsing and storage."""

    def scan(self) -> Iterator[Source | Finding]:
        """Enumerate a fresh snapshot, reporting any gaps as errors.

        Yields:
            Sources or findings for failed listings and reads.

        Raises:
            OSError: If the scan is interrupted before completion.
        """
        ...


@dataclass(frozen=True)
class LocalMarkdownConnector:
    """Read Markdown only below the three approved directories.

    Attributes:
        root: Knowledge base directory, also the origin of source paths.
    """

    root: Path = ROOT

    def scan(self) -> Iterator[Source | Finding]:
        """Discover files recursively without following links outside the corpus.

        Yields:
            Raw sources and safe errors. Missing folders never imply deletions.
        """
        for folder, kind in FOLDERS.items():
            pending = [self.root / folder]
            while pending:
                directory = pending.pop()
                try:
                    if directory.is_symlink():
                        raise OSError
                    entries = sorted(directory.iterdir())
                except OSError:
                    yield Finding(directory.relative_to(self.root).as_posix(),
                                  "listing_failed", "Check directory access and links.")
                    continue
                for path in entries:
                    relative = path.relative_to(self.root).as_posix()
                    if path.name.casefold() == "knowledge_base_ground_truth.md":
                        continue
                    try:
                        mode = path.lstat().st_mode
                        if stat.S_ISDIR(mode):
                            pending.append(path)
                        elif stat.S_ISLNK(mode):
                            yield Finding(relative, "symlink", "Use a regular source file.")
                        elif path.suffix.lower() == ".md":
                            if not stat.S_ISREG(mode):
                                raise OSError
                            yield Source(relative, kind, path.read_bytes())
                    except OSError:
                        yield Finding(relative, "read_failed", "Check file type and read access.")


@dataclass(frozen=True)
class Document(Source):
    """Validated source with unmodified Markdown body and parsed front matter.

    Attributes:
        document_id: Identity declared by the source, independent of filename.
        metadata: All original YAML fields, including unknown extensions.
        content: Body after the closing delimiter, preserving line endings.
        content_hash: SHA-256 of the complete original bytes including front matter.
    """

    document_id: str
    metadata: dict[str, object] = field(repr=False)
    content: str = field(repr=False)
    content_hash: str


@dataclass(frozen=True)
class LoadResult:
    """One scan with accepted documents, diagnostics and deletion safeguards.

    Attributes:
        correlation_id: Generated identifier shared by this scan's log entries.
        documents: Valid records with unambiguous identities.
        findings: Errors and nonblocking warnings, including rejected paths.
        scan_complete: Whether source discovery and reading finished without gaps.
        confirmed_deletions: Absent prior paths only when the scan is error-free.
    """

    correlation_id: str
    documents: tuple[Document, ...]
    findings: tuple[Finding, ...]
    scan_complete: bool
    confirmed_deletions: frozenset[str]


def _validate(source: Source, metadata: dict[str, object]) -> list[Finding]:
    """Check the corpus schema without changing parsed values.

    Args:
        source: Original source for attribution.
        metadata: String-keyed YAML mapping.

    Returns:
        All field problems and advisory flags for later evidence handling.
    """
    findings: list[Finding] = []
    identity = metadata.get("document_id")
    # Only this synthetic corpus is approved for outbound embedding. Reject
    # explicit nulls and unfamiliar scopes rather than defaulting them to public.
    if metadata.get("access_scope", "public_synthetic") != "public_synthetic":
        findings.append(Finding(source.source_path, "unsupported_access_scope",
                                "Only public synthetic sources are eligible.", "access_scope"))

    def issue(key: str, code: str, message: str, *, warning: bool = False) -> None:
        """Append a field finding, retaining a supplied textual identity."""
        findings.append(Finding(source.source_path, code, message, key,
                                "warning" if warning else "error",
                                identity if isinstance(identity, str) else None))

    for key in ("document_id", "title", "source_system", "service", "version",
                "status", "owner", "superseded_by"):
        value = metadata.get(key)
        if key == "owner" and (value is None or (isinstance(value, str) and not value.strip())):
            issue(key, "missing_owner", "Owner unknown. Verify routing separately.", warning=True)
        elif key == "superseded_by" and key not in metadata:
            continue
        elif not isinstance(value, str) or not value.strip():
            issue(key, "missing_field" if key not in metadata else "invalid_text",
                  "Supply a nonempty string.")

    for key in ("related_incidents", "supersedes"):
        if key == "supersedes" and key not in metadata:
            continue
        items = metadata.get(key)
        if not isinstance(items, list) or not all(isinstance(v, str) and v.strip() for v in items):
            issue(key, "missing_field" if key not in metadata else "invalid_list",
                  "Supply a list of nonempty references or an empty list.")
        elif key == "supersedes" and items:
            issue(key, "supersession", "Check the scope of superseded guidance.", warning=True)

    dates: dict[str, date] = {}
    for key in ("created", "last_updated", "effective_from", "valid_through"):
        if key not in metadata:
            if key in ("created", "last_updated"):
                issue(key, "missing_field", "Supply a YYYY-MM-DD date.")
            continue
        value = metadata[key]
        # PyYAML returns date objects for unquoted calendar dates.
        try:
            if type(value) is date:
                dates[key] = value
            elif isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
                dates[key] = date.fromisoformat(value)
            else:
                raise ValueError
        except ValueError:
            issue(key, "invalid_date", "Use a valid YYYY-MM-DD calendar date.")
    for start, end in (("created", "last_updated"), ("effective_from", "valid_through")):
        if start in dates and end in dates and dates[start] > dates[end]:
            issue(end, "date_order", f"Date must be on or after {start}.")

    if "updated_time_utc" in metadata:
        clock = metadata["updated_time_utc"]
        try:
            if not isinstance(clock, str) or not re.fullmatch(r"[0-9]{2}:[0-9]{2}:[0-9]{2}", clock):
                raise ValueError
            time.fromisoformat(clock)
        except ValueError:
            issue("updated_time_utc", "invalid_time", "Use a quoted UTC time in HH:MM:SS.")

    if metadata.get("service") == "EmberVault":
        issue("service", "service_alias", "Known service alias. Preserve source spelling.", warning=True)
    if metadata.get("status") in ("Draft", "Superseded"):
        issue("status", "limited_authority", "Review status before using guidance.", warning=True)
    return findings


def _duplicate_keys(header: str) -> bool:
    """Check mapping nodes before safe_load can discard an earlier field.

    Args:
        header: YAML front matter without delimiters.

    Returns:
        Whether any mapping contains duplicate keys.

    Raises:
        yaml.YAMLError: For malformed YAML or unsupported merge keys.
    """
    pending = [yaml.compose(header, Loader=yaml.SafeLoader)]
    seen = set()
    while pending:
        node = pending.pop()
        if node is None or node in seen:
            continue
        seen.add(node)
        if isinstance(node, yaml.SequenceNode):
            pending.extend(node.value)
        elif isinstance(node, yaml.MappingNode):
            keys = set()
            for key, value in node.value:
                # Merge keys can introduce implicit overrides in a second pass.
                if not isinstance(key, yaml.ScalarNode) or key.tag == "tag:yaml.org,2002:merge":
                    raise yaml.YAMLError("Use explicit scalar metadata keys")
                if key.value in keys:
                    return True
                keys.add(key.value)
                pending.append(value)
    return False


def _parse(source: Source) -> tuple[Document | None, list[Finding]]:
    """Separate safe YAML parsing from application-level field validation.

    Args:
        source: UTF-8 Markdown with a leading YAML block.

    Returns:
        A candidate record when identity is available and any diagnostics.
    """
    path = source.source_path
    try:
        text = source.raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        return None, [Finding(path, "encoding", "Save the document as UTF-8.")]
    if not text.strip():
        return None, [Finding(path, "empty_file", "Supply a nonempty document.")]
    # Match standalone delimiters only. Later Markdown rules belong to the body.
    parts = re.split(r"(?m)^---[ \t]*\r?(?:\n|$)", text, maxsplit=2)
    if len(parts) != 3 or parts[0]:
        return None, [Finding(path, "front_matter", "Enclose leading YAML in --- lines.")]
    try:
        if _duplicate_keys(parts[1]):
            return None, [Finding(path, "duplicate_yaml_key", "Remove duplicate YAML keys.")]
        metadata = yaml.safe_load(parts[1])
    except (yaml.YAMLError, ValueError, OverflowError, RecursionError):
        # Parser exceptions can carry excerpts of the source.
        return None, [Finding(path, "invalid_yaml", "Correct YAML syntax, tags or dates.")]
    if not isinstance(metadata, dict) or not all(isinstance(k, str) for k in metadata):
        return None, [Finding(path, "invalid_mapping", "Supply a YAML mapping with text keys.")]
    findings = _validate(source, metadata)
    identity = metadata.get("document_id")
    if not isinstance(identity, str) or not identity.strip():
        return None, findings
    if not parts[2].strip():
        findings.append(Finding(path, "empty_body", "Supply Markdown after the header.",
                                document_id=identity))
    # Retain identifiable invalid candidates until duplicate checks are complete.
    return Document(path, source.document_type, source.raw_bytes, identity, metadata,
                    parts[2], hashlib.sha256(source.raw_bytes).hexdigest()), findings


def load_documents(connector: SourceConnector, previous_paths: Iterable[str] = ()) -> LoadResult:
    """Scan once, logging safe outcomes and withholding ambiguous identities.

    Args:
        connector: Source of raw Markdown and discovery errors.
        previous_paths: Relative paths from the same connector's last good scan.

    Returns:
        Valid documents, findings and confirmed absent paths. No files are deleted.
    """
    correlation_id = uuid4().hex
    candidates: list[Document] = []
    findings: list[Finding] = []
    seen: set[str] = set()
    complete = True
    try:
        for entry in connector.scan():
            if isinstance(entry, Finding):
                findings.append(entry)
                if entry.severity == "error":
                    complete = False
                continue
            seen.add(entry.source_path)
            document, issues = _parse(entry)
            findings.extend(issues)
            if document:
                candidates.append(document)
    except OSError:
        complete = False
        findings.append(Finding("", "scan_failed", "Restore source access and repeat the scan."))

    counts = Counter(doc.document_id for doc in candidates)
    for doc in candidates:
        if counts[doc.document_id] > 1:
            findings.append(Finding(doc.source_path, "duplicate_id", "Assign distinct document IDs.",
                                    "document_id", document_id=doc.document_id))
    rejected = {f.source_path for f in findings if f.severity == "error"}
    accepted = tuple(doc for doc in candidates if doc.source_path not in rejected)
    deleted = frozenset(previous_paths).difference(seen) if complete and not rejected else frozenset()

    def log(identity: str | None, outcome: str, code: str, level: int, message: str) -> None:
        """Emit structured fields without paths, source excerpts or exception text."""
        # Only project-format IDs are safe to echo from untrusted front matter.
        safe_id = identity if identity and re.fullmatch(r"(RB|PM|TG)-[A-Z]{2}", identity) else None
        LOGGER.log(level, message, extra={
            "correlation_id": correlation_id, "document_id": safe_id,
            "outcome": outcome, "code": code,
        })

    for finding in findings:
        log(finding.document_id, finding.severity, finding.code,
            logging.ERROR if finding.severity == "error" else logging.WARNING,
            finding.message)
    for doc in accepted:
        log(doc.document_id, "accepted", "validated", logging.INFO, "Document validated.")
    return LoadResult(correlation_id, accepted, tuple(findings), complete, deleted)
