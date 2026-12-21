"""Check D1–D10 against the sources and exercise unrelated synthetic layouts."""

import re
from copy import deepcopy
from dataclasses import replace
from datetime import date
from hashlib import sha256

import pytest

from src.document_cleaner import CleanDocument, clean_documents
from src.document_loader import LocalMarkdownConnector, load_documents


@pytest.fixture(scope="module")
def corpus() -> dict[str, CleanDocument]:
    """Return processed fixtures while checking source and metadata immutability."""
    result = load_documents(LocalMarkdownConnector())
    assert result.scan_complete and all(f.severity == "warning" for f in result.findings)
    before = deepcopy(result.documents)
    processed = clean_documents(result.documents)
    assert before == result.documents
    assert len(processed) == len(before)
    return {d.source.document_id: d for d in processed}


def test_exact_and_section_scope(corpus: dict[str, CleanDocument]) -> None:
    """D1, D4, D5. Keep both citations and limit supersession to one card."""
    guide, book = corpus["TG-QD"], corpus["RB-QD"]
    assert "owner" not in guide.source.metadata
    assert guide.sections[1].exact == ("RB-QD#Q2",)
    assert book.sections[1].exact == ("TG-QD#Q2",)
    assert guide.sections[1].body == book.sections[1].body
    assert guide.source.source_path != book.source.source_path
    assert [s.label for s in guide.sections if s.status == "Superseded"] == ["Q4"]
    assert guide.sections[3].replacements == ("RB-QD",)
    assert "QD-IDX-429" in guide.sections[2].body
    assert "full rate" in guide.sections[3].body
    assert "quarter rate" in book.sections[3].body


def test_versions(corpus: dict[str, CleanDocument]) -> None:
    """D2–D3. Four overlapping sections must retain incompatible instructions."""
    old, new = corpus["TG-RL"], corpus["RB-RL"]
    for section in old.sections:
        assert section.near == (f"RB-RL#{section.label}",)
        assert section.status == "Superseded" and section.replacements == ("RB-RL",)
    assert "FIN-EXP-2" in old.sections[1].body and "omit currencyCode" in old.sections[1].body
    assert "FIN-EXP-3" in new.sections[1].body and "null marker" in new.sections[1].body
    assert "new delivery reference" in old.sections[2].body
    assert "original idempotency key" in new.sections[2].body
    assert "RL-DB-408" in new.sections[4].body


def test_layout(corpus: dict[str, CleanDocument]) -> None:
    """D6–D8. Restore the worksheet boundary and preserve the extra cell."""
    doc = corpus["TG-EV"]
    assert doc.service == "Ember Vault" and doc.source.metadata["service"] == "EmberVault"
    assert [s.label for s in doc.sections] == ["E1", "E2", "E3", "E4"]
    backup = doc.sections[2]
    assert "EV-LOCK-507" in backup.body and "EV-LOCK-507" not in doc.sections[1].body
    assert "Writer | last heartbeat | no new heartbeat (note: check both nodes)" in backup.body
    assert "five minutes apart" in backup.body and "both nodes" in backup.body
    assert sum(c.action == "boilerplate" for c in doc.changes) == 4
    assert all("Shift reference" not in s.body and "Printed copies" not in s.body
               for s in doc.sections)
    assert {"alias", "spacing", "heading", "table"} <= {c.action for c in doc.changes}
    assert all(c.reason for c in doc.changes)


def test_log(corpus: dict[str, CleanDocument]) -> None:
    """D9. Verify every original sentence, including the backlog after first success."""
    doc = corpus["PM-QD"]
    log = doc.sections[1].body
    entries = [line for line in doc.source.content.splitlines() if line.startswith("**")]
    assert len(entries) == 9
    for line in entries:
        stamp, text = line.split(" — ")
        assert log.count(stamp) == 1
        for sentence in re.split(r"(?<=\.) ", text):
            assert sentence in log
    assert log.count("Keep the original event reference") == 1
    assert "780 seconds" in log.split("07:10 UTC")[1].split("08:10 UTC")[0]
    assert len(log) < sum(map(len, entries))


def test_draft(corpus: dict[str, CleanDocument]) -> None:
    """D10. A blank counter and pending approval remain unresolved."""
    handoff = corpus["TG-DR"].sections[2]
    assert handoff.status == "Draft"
    assert "counter delta:\n" in handoff.body and "pending transport owner" in handoff.body
    assert "(not attached)" in handoff.body and "Leave the change request pending" in handoff.body


def test_independent_layout(corpus: dict[str, CleanDocument]) -> None:
    """Recover an unrelated heading, leaving repeated warnings and code alone."""
    source = corpus["RB-DR"].source
    body = "# Topic\n##Z7 | Test\nStop now.\nStop now.\n~~~\n##fake\n~~~\n"
    doc = replace(source, content=body, raw_bytes=body.encode(),
                  content_hash=sha256(body.encode()).hexdigest())
    cleaned, = clean_documents([doc])
    section, = cleaned.sections
    assert section.label == "Z7" and section.body.count("Stop now.") == 2
    assert "##fake" in section.body
    assert section.span == (2, 7)


@pytest.mark.parametrize(("status", "day", "applies"), [
    ("Draft", 10, False), ("Approved", 9, False), ("Approved", 10, True),
    ("Approved", 11, True), ("Approved", 12, False),
])
def test_replacement_window(corpus: dict[str, CleanDocument], status: str,
                            day: int, applies: bool) -> None:
    """M1 requires an approved replacement inside both inclusive date boundaries."""
    target = corpus["TG-QD"].source
    book = corpus["RB-QD"].source
    book = replace(book, metadata=dict(book.metadata, status=status,
                                      effective_from="2026-12-10", valid_through="2026-12-11"))
    guide, _ = clean_documents([target, book], as_of=date(2026, 12, day))
    assert (guide.sections[3].status == "Superseded") == applies
    assert any(c.action == "unresolved" for c in guide.changes) != applies
    assert guide.sections[2].status == "Published"


def test_conflicting_replacements(corpus: dict[str, CleanDocument]) -> None:
    """M1 records competing approved declarations without choosing by input order."""
    book = corpus["RB-QD"].source
    other = replace(book, document_id="RB-ZZ", metadata=dict(book.metadata, document_id="RB-ZZ"))
    guide, *_ = clean_documents([corpus["TG-QD"].source, book, other])
    assert guide.sections[3].status == "Published" and not guide.sections[3].replacements
    assert any(c.action == "conflict" for c in guide.changes)


def test_table_boundaries(corpus: dict[str, CleanDocument]) -> None:
    """M3 preserves empty boundary cells, literal pipes and surplus row notes."""
    body = ("## Example\n| A | B | C |\n| --- | --- | --- |\n"
            "|| second | third | extra |\n| first | second ||\n| a | b || note |\n"
            r"| first | x\|y | third |" + "\n")
    doc = replace(corpus["RB-DR"].source, content=body, raw_bytes=body.encode())
    cleaned, = clean_documents([doc])
    rows = cleaned.sections[0].body.splitlines()
    assert rows[2:] == ["|  | second | third (note: extra) |", "| first | second ||",
                       "| a | b (note: note) |  |", r"| first | x\|y | third |"]
