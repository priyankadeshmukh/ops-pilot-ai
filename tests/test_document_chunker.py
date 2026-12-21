"""Verify section provenance, information retention and deterministic chunk IDs."""

from dataclasses import replace
from datetime import datetime, timedelta
from hashlib import sha256

import pytest

from src.document_chunker import chunk_documents
from src.document_cleaner import CleanDocument, clean_documents
from src.document_loader import LocalMarkdownConnector, load_documents


@pytest.fixture(scope="module")
def documents() -> tuple[CleanDocument, ...]:
    """Load source evidence locally without reading evaluation answers."""
    result = load_documents(LocalMarkdownConnector())
    assert result.scan_complete and not any(f.severity == "error" for f in result.findings)
    return clean_documents(result.documents)


@pytest.mark.parametrize(("size", "overlap"), [(1100, 120), (300, 35), (200, 0)])
def test_coverage(documents: tuple[CleanDocument, ...], size: int, overlap: int) -> None:
    """Reconstruct each section at multiple sizes, including all log observations."""
    chunks = chunk_documents(documents, chunk_size=size, chunk_overlap=overlap)
    assert len(chunks) == len({c.chunk_id for c in chunks})
    for doc in documents:
        for section in doc.sections:
            parts = [c for c in chunks if c.metadata["document_id"] == doc.source.document_id
                     and c.metadata["source_span"] == section.span]
            assert parts
            covered = set()
            for i, chunk in enumerate(parts):
                m = chunk.metadata
                assert m["section"] == section.label and m["position"] == i
                assert m["source_hash"] == doc.source.content_hash
                assert m["source_path"] == doc.source.source_path
                assert m["heading_path"] == tuple(h.split(" ", 1)[1] for h in section.headings)
                assert m["content_hash"] == sha256(chunk.text.encode()).hexdigest()
                assert m["access_scope"] == "public_synthetic"
                assert datetime.fromisoformat(m["ingestion_timestamp"]).utcoffset() == timedelta(0)
                prefix = section.headings[-1] + "\n\n"
                assert chunk.text.startswith(prefix)
                body = chunk.text[len(prefix):]
                start = m["body_offset"]
                assert section.body.startswith(body, start)
                covered.update(range(start, start + len(body)))
            assert all(i in covered or char.isspace() for i, char in enumerate(section.body))
            if size == 1100 and len(section.body) + len(prefix) <= size:
                assert len(parts) == 1


def test_citation_identity(documents: tuple[CleanDocument, ...]) -> None:
    """D1–D5. Preserve both sources, historical scope and metadata revisions."""
    chunks = chunk_documents(documents)
    repeat = chunk_documents(reversed(documents))
    assert {c.chunk_id for c in chunks} == {c.chunk_id for c in repeat}
    by_ref = {(c.metadata["document_id"], c.metadata["section"]): c for c in chunks}
    a, b = by_ref["RB-QD", "Q2"], by_ref["TG-QD", "Q2"]
    assert a.chunk_id != b.chunk_id and a.text == b.text
    assert a.metadata["content_hash"] == b.metadata["content_hash"]
    assert a.metadata["exact_duplicates"] == ("TG-QD#Q2",)
    assert b.metadata["owner"] is None
    card = by_ref["TG-QD", "Q4"].metadata
    assert card["section_status"] == "Superseded" and card["document_status"] == "Published"
    old, new = by_ref["TG-RL", "L3"], by_ref["RB-RL", "L3"]
    assert old.metadata["valid_through"] == "2026-09-22"
    assert new.metadata["effective_from"] == "2026-09-23"
    assert old.metadata["near_duplicates"] == ("RB-RL#L3",)
    assert "complete accounting period" in old.text and "original idempotency key" in new.text
    assert "positive or indeterminate receipt blocks replay" in new.text


def test_complementary_sources(documents: tuple[CleanDocument, ...]) -> None:
    """D6–D10. Keep paired observations, separate authorisation and missing facts."""
    chunks = chunk_documents(documents)
    lookup = {(c.metadata["document_id"], c.metadata["section"]): c for c in chunks}
    guide, book = lookup["TG-EV", "E3"], lookup["RB-EV", "E3"]
    assert guide.metadata["service"] == "Ember Vault"
    assert guide.metadata["raw_service"] == "EmberVault"
    assert "check both nodes" in guide.text and "five minutes apart" in guide.text
    assert "backup lead approval" in book.text and "sample restore" in book.text
    assert not guide.metadata["exact_duplicates"] and not book.metadata["exact_duplicates"]
    assert all("Printed copies expire" not in c.text for c in chunks)
    assert "counter delta:\n" in lookup["TG-DR", "D3"].text
    assert lookup["TG-DR", "D3"].metadata["section_status"] == "Draft"
    assert "restore the saved profile pair" in lookup["RB-DR", "D3"].text
    assert any("07:10 UTC" in c.text and "780 seconds" in c.text for c in chunks)


def test_nested_and_atomic(documents: tuple[CleanDocument, ...]) -> None:
    """Keep headings, identifiers, table headers and oversized rows together."""
    body = ("# Handbook\n## Safety\n### Checks\n" + "Record TECH-ABC-409 first. " * 12
            + "\n\nCode | Result\n--- | ---\nA | " + "stop " * 30 + "\n")
    source = replace(documents[0].source, content=body, raw_bytes=body.encode(),
                     content_hash=sha256(body.encode()).hexdigest())
    docs = clean_documents([source])
    chunks = chunk_documents(docs, chunk_size=85, chunk_overlap=22)
    assert all(c.metadata["heading_path"] == ("Handbook", "Safety", "Checks") for c in chunks)
    assert all("TECH-" not in c.text.replace("TECH-ABC-409", "") for c in chunks)
    assert "Code | Result" in chunks[-1].text and chunks[-1].text.count("stop") == 30
    assert any(b.metadata["body_offset"] < a.metadata["body_offset"] + len(a.text.split("\n\n", 1)[1])
               for a, b in zip(chunks, chunks[1:]))


def test_invalid_settings_and_loss(documents: tuple[CleanDocument, ...]) -> None:
    """Reject invalid budgets, missing terms, mismatched source data and duplicate IDs."""
    doc = documents[0]
    for size, overlap in [(0, 0), (4, 4), (5, -1)]:
        with pytest.raises(ValueError):
            chunk_documents([doc], chunk_size=size, chunk_overlap=overlap)
    with pytest.raises(ValueError, match="Source terms"):
        chunk_documents([replace(doc, sections=(replace(doc.sections[0], body="lost"),))])
    with pytest.raises(ValueError, match="Uncovered"):
        chunk_documents([replace(doc, sections=doc.sections[1:])])
    with pytest.raises(ValueError, match="provenance"):
        chunk_documents([replace(doc, source=replace(doc.source, raw_bytes=b"changed"))])
    with pytest.raises(ValueError, match="Duplicate"):
        chunk_documents([doc, doc])


def test_repeat_offsets(documents: tuple[CleanDocument, ...]) -> None:
    """M2 repeated lines before a protected table map to every original occurrence."""
    heading = "## A1 | Status\n\n"
    body = heading + "Hold.\n" * 18 + "Code | Tests\n--- | ---\nA | B"
    source = replace(documents[0].source, content=body, raw_bytes=body.encode(),
                     content_hash=sha256(body.encode()).hexdigest())
    chunks = chunk_documents(clean_documents([source]), chunk_size=len(heading) + 10,
                             chunk_overlap=9)
    assert [c.metadata["body_offset"] for c in chunks] == list(range(0, 109, 6))
    assert chunks[-1].text.endswith("A | B")
