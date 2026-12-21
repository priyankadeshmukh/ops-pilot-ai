"""Protect source fidelity, metadata validation and conservative scan semantics."""

import hashlib
import logging
from collections.abc import Iterator
from pathlib import Path

import pytest

from src.document_loader import LocalMarkdownConnector, Source, load_documents

HEADER = """---
document_id: RB-AA
title: Example
source_system: Confluence
service: Sample
version: "1.0"
status: Approved
owner: Support
created: 2026-01-01
last_updated: "2026-02-01"
related_incidents: []
extra: original
---
"""
SAMPLE = HEADER + "# Original\n\n---\nBody\n"


@pytest.fixture
def root(tmp_path: Path) -> Path:
    """Create an empty source tree with no dependence on the bundled corpus."""
    for folder in ("runbooks", "postmortems", "troubleshooting"):
        (tmp_path / folder).mkdir()
    return tmp_path


def test_dynamic_discovery_and_original_bytes(root: Path) -> None:
    """Preserve BOM, CRLF, internal rules and metadata across changing scans."""
    connector = LocalMarkdownConnector(root)
    directory = root / "runbooks" / "nested"
    directory.mkdir()
    for name in ("incidents.csv", "knowledge_base_ground_truth.md"):
        (directory / name).write_text(SAMPLE)
    (root / "outside.md").write_text(SAMPLE)
    assert not load_documents(connector).documents
    raw = SAMPLE.replace("\n", "\r\n").encode("utf-8-sig")
    path = directory / "new.MD"
    path.write_bytes(raw)
    result = load_documents(connector)
    assert result.scan_complete and not result.findings
    doc, = result.documents
    assert doc.source_path == "runbooks/nested/new.MD"
    assert doc.document_type == "runbook" and doc.document_id == "RB-AA"
    assert doc.raw_bytes == path.read_bytes() == raw
    assert doc.content == "# Original\r\n\r\n---\r\nBody\r\n"
    assert doc.metadata["extra"] == "original"
    assert doc.content_hash == hashlib.sha256(raw).hexdigest()
    path.write_bytes(raw.replace(b"original", b"changed"))
    assert load_documents(connector).documents[0].content_hash != doc.content_hash
    path.unlink()
    assert load_documents(connector, [doc.source_path]).confirmed_deletions == {doc.source_path}


@pytest.mark.parametrize(("data", "code"), [
    (b" ", "empty_file"), (b"\xff", "encoding"), (b"# Text", "front_matter"),
    (b"---\ntitle: x", "front_matter"), (HEADER.encode(), "empty_body"),
    (b"---\n[broken\n---\nbody", "invalid_yaml"),
    (b"---\n!!python/object:abc {}\n---\nbody", "invalid_yaml"),
    (b"---\n- value\n---\nbody", "invalid_mapping"),
    (b"---\n{}\n---\nbody", "missing_field"),
])
def test_bad_source_isolated(root: Path, data: bytes, code: str) -> None:
    """Reject a broken source without losing valid neighbours or confirming removals."""
    (root / "postmortems/bad.md").write_bytes(data)
    (root / "runbooks/good.md").write_text(SAMPLE.replace("RB-AA", "RB-BB"))
    result = load_documents(LocalMarkdownConnector(root), ["prior.md"])
    assert [doc.document_id for doc in result.documents] == ["RB-BB"]
    assert result.scan_complete and not result.confirmed_deletions
    assert result.findings[0].code == code


@pytest.mark.parametrize(("key", "value", "code"), [
    ("title", " ", "invalid_text"), ("version", "2.0", "invalid_text"),
    ("service", "false", "invalid_text"), ("document_id", "null", "invalid_text"),
    ("related_incidents", "[123]", "invalid_list"), ("supersedes", "old", "invalid_list"),
    ("created", '"2026-02-30"', "invalid_date"), ("last_updated", "2025-12-31", "date_order"),
    ("updated_time_utc", '"24:00:00"', "invalid_time"), ("owner", "[]", "invalid_text"),
])
def test_schema_after_safe_parsing(root: Path, key: str, value: str, code: str) -> None:
    """Check calendar boundaries, chronology and field types independently of YAML."""
    lines = [line for line in SAMPLE.splitlines() if not line.startswith(key + ":")]
    lines.insert(1, f"{key}: {value}")
    (root / "runbooks/test.md").write_text("\n".join(lines))
    result = load_documents(LocalMarkdownConnector(root))
    assert not result.documents
    assert [(f.field, f.code) for f in result.findings] == [(key, code)]


def test_advisories_preserve_evidence(root: Path) -> None:
    """Leave alias, draft, missing owner and section reference intact."""
    text = SAMPLE.replace("owner: Support", "supersedes: [TG-AA#X1]")
    text = text.replace("Sample", "EmberVault").replace("Approved", "Draft")
    (root / "troubleshooting/example.md").write_text(text)
    result = load_documents(LocalMarkdownConnector(root))
    doc, = result.documents
    assert "owner" not in doc.metadata and doc.metadata["service"] == "EmberVault"
    assert doc.metadata["supersedes"] == ["TG-AA#X1"]
    assert {f.code for f in result.findings} == {
        "missing_owner", "service_alias", "limited_authority", "supersession",
    }
    assert all(f.severity == "warning" for f in result.findings)


def test_duplicate_identity(root: Path) -> None:
    """Report both conflicting paths even if one has another validation failure."""
    (root / "runbooks/a.md").write_text(SAMPLE)
    (root / "postmortems/b.md").write_text(SAMPLE.replace("title: Example", "title: null"))
    result = load_documents(LocalMarkdownConnector(root))
    assert not result.documents
    assert {f.source_path for f in result.findings if f.code == "duplicate_id"} == {
        "runbooks/a.md", "postmortems/b.md",
    }


def test_missing_directory_and_symlink(root: Path) -> None:
    """Missing folders and links to excluded evidence must fail closed."""
    (root / "runbooks").rmdir()
    (root / "private.md").write_text(SAMPLE)
    (root / "postmortems/link.md").symlink_to(root / "private.md")
    result = load_documents(LocalMarkdownConnector(root), ["runbooks/old.md"])
    assert not result.scan_complete and not result.confirmed_deletions and not result.documents
    assert {f.code for f in result.findings} == {"listing_failed", "symlink"}


def test_unreadable_source(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Simulate denied reads even under a privileged test account."""
    (root / "runbooks/example.md").write_text(SAMPLE)

    def deny(path: Path) -> bytes:
        """Raise a permission error instead of returning file bytes."""
        raise PermissionError(path)

    monkeypatch.setattr(Path, "read_bytes", deny)
    result = load_documents(LocalMarkdownConnector(root), ["previous.md"])
    assert not result.scan_complete and not result.confirmed_deletions
    assert result.findings[0].code == "read_failed"


def test_interrupted_connector_and_logging(caplog: pytest.LogCaptureFixture) -> None:
    """Correlate partial results without leaking source, parser or connector secrets."""
    class Interrupted:
        """Simulate a remote connector failing during enumeration."""

        def scan(self) -> Iterator[Source]:
            """Yield valid and malformed sources before a transport failure."""
            yield Source("private", "runbook", SAMPLE.replace("Body", "SECRET").encode())
            yield Source("SECRET", "runbook", b"---\ntitle: [SECRET\n---\ntext")
            raise OSError("SECRET")

    with caplog.at_level(logging.INFO, logger="src.document_loader"):
        result = load_documents(Interrupted(), ["previous.md"])
    assert not result.scan_complete and not result.confirmed_deletions
    assert {record.correlation_id for record in caplog.records} == {result.correlation_id}
    assert {record.code for record in caplog.records} == {"invalid_yaml", "scan_failed", "validated"}
    assert any(r.document_id == "RB-AA" and r.outcome == "accepted" for r in caplog.records)
    assert all("SECRET" not in str(vars(record)) for record in caplog.records)


@pytest.mark.parametrize("duplicate", ['"status": Draft', "document_id: RB-BB", "nested: {k: a, k: b}"])
def test_duplicate_keys(root: Path, duplicate: str) -> None:
    """H2 rejects ambiguous keys before the YAML mapping discards evidence."""
    (root / "runbooks/a.md").write_text(SAMPLE.replace("extra: original", duplicate))
    result = load_documents(LocalMarkdownConnector(root), ["old.md"])
    assert not result.documents and not result.confirmed_deletions
    assert [issue.code for issue in result.findings] == ["duplicate_yaml_key"]
