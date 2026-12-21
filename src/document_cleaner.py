"""Build auditable working sections without editing or dropping source records."""

import re
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime
from itertools import combinations
from typing import cast

from src.document_loader import Document

SERVICE_ALIASES = {"EmberVault": "Ember Vault"}
# Require both a repeated line and a narrow page-furniture pattern.
_BANNER = re.compile(
    r"(?:[A-Z ]+ / [A-Z ]+ \| (?:Shift|Desk|Quick) reference|"
    r"[\w ]+ copy • [\w ]+ • Printed copies expire at [a-z ]+)"
)
_LOG = re.compile(r"^(\*\*\d\d:\d\d(?::\d\d)? UTC\*\* [—-] )(.+)$")
_HEADING = re.compile(r"^(#{1,6}) (.+)$")


@dataclass(frozen=True)
class Change:
    """One working-copy decision, traceable to an inclusive source line range.

    Attributes:
        action: Machine-readable operation.
        reason: Why the input was changed or linked.
        span: Original file lines, or None for document metadata.
        before: Original value. Keep out of logs.
        after: Replacement or evidence link. Keep out of logs.
    """

    action: str
    reason: str
    span: tuple[int, int] | None
    before: str = field(repr=False)
    after: str = field(repr=False)


@dataclass(frozen=True)
class Section:
    """One evidence occurrence with its original citation and applicability.

    Attributes:
        headings: Ancestor and current headings including Markdown markers.
        label: Literal section identifier or heading text.
        body: Cleaned evidence without headings.
        span: Inclusive, one-based lines in the original file.
        status: Source status unless explicitly superseded.
        replacements: Sources declaring replacement of this scope.
        exact: Other occurrences of identical section evidence.
        near: Similar passages that must remain independent.
    """

    headings: tuple[str, ...]
    label: str
    body: str = field(repr=False)
    span: tuple[int, int]
    status: str
    replacements: tuple[str, ...] = ()
    exact: tuple[str, ...] = ()
    near: tuple[str, ...] = ()


@dataclass(frozen=True)
class CleanDocument:
    """Keep the original document, canonical service, sections and audit trail."""

    source: Document
    service: str
    sections: tuple[Section, ...]
    changes: tuple[Change, ...]


def _layout(doc: Document, changes: list[Change]) -> list[tuple[int, str, bool]]:
    """Repair export formatting while retaining original line numbers.

    Args:
        doc: Validated Markdown source.
        changes: Append-only audit trail for this document.

    Returns:
        Numbered lines and whether each belongs to a fenced block.
    """
    prefix = doc.raw_bytes[:-len(doc.content.encode())]
    first = prefix.count(b"\n") + 1
    lines = doc.content.splitlines()
    if "\r" in doc.content:
        changes.append(Change("newline", "Use consistent line endings",
                              (first, first + len(lines) - 1), "CR/CRLF", "LF"))
    counts = Counter(" ".join(line.split()) for line in lines)
    output: list[tuple[int, str, bool]] = []
    fence = ""
    width = 0
    for number, raw in enumerate(lines, first):
        span = (number, number)
        marker = raw.lstrip()[:3]
        if fence or marker in ("```", "~~~"):
            output.append((number, raw, True))
            if not fence:
                fence = marker
            elif marker == fence:
                fence = ""
            width = 0
            continue

        key = " ".join(raw.split())
        if counts[key] > 1 and _BANNER.fullmatch(key):
            changes.append(Change("boilerplate", "Repeated print furniture", span, raw, ""))
            continue
        # Leave indentation and inline code intact. Never flatten a table to prose.
        line = raw.rstrip()
        if "`" not in raw and not raw.startswith(("    ", "\t")):
            line = re.sub(r"(?<=\S)[ \t]{2,}", " ", line)
        if not line and (not output or not output[-1][1]):
            changes.append(Change("blank", "Redundant blank line", span, raw, ""))
            continue
        if line != raw:
            changes.append(Change("spacing", "Regularise export spacing", span, raw, line))
        repaired = re.sub(r"^(#{2,6})(?=[A-Za-z0-9])", r"\1 ", line)
        if repaired != line:
            changes.append(Change("heading", "Missing heading separator", span, line, repaired))
            line = repaired

        # Only the outermost pipes are borders. A second pipe represents
        # an empty cell whose position can change the meaning of the row.
        cells = re.split(r"(?<!\\)\|", line.strip())
        left_border = cells[0] == ""
        right_border = cells[-1] == ""
        cells = cells[int(left_border):len(cells) - int(right_border)]
        if len(cells) < 2:
            width = 0
        elif all(re.fullmatch(r":?-{3,}:?", cell.strip()) for cell in cells):
            width = len(cells)
        elif width and len(cells) > width:
            # Surplus cells are notes on the same row, never new observations.
            row = [cell.strip() for cell in cells[:width]]
            notes = [cell.strip() for cell in cells[width:] if cell.strip()]
            if notes:
                column = max((i for i, cell in enumerate(row) if cell), default=width - 1)
                row[column] += " (note: " + " / ".join(notes) + ")"
            fixed = ("| " if left_border else "") + " | ".join(row) + (" |" if right_border else "")
            changes.append(Change("table", "Attach surplus cells to their row", span, line, fixed))
            line = fixed
        output.append((number, line, False))
    return output


def _compact(lines: list[tuple[int, str, bool]], changes: list[Change]) -> str:
    """Factor identical surrounding sentences out of timestamped log entries.

    Args:
        lines: One section's numbered lines with fence flags.
        changes: Audit trail receiving each affected entry.

    Returns:
        Text retaining every timestamp and the common instructions once.
    """
    entries = {}
    for number, text, fenced in lines:
        match = _LOG.fullmatch(text)
        if match and not fenced:
            entries[number] = (match[1], re.split(r"(?<=[.!?]) +", match[2]))
    output = []
    if len(entries) >= 3:
        rows = [sentences for _, sentences in entries.values()]
        # Only factor whole sentences common to every entry, never repeated
        # measurements or partial phrases such as "no" versus "one".
        for index in (0, -1):
            common = []
            while all(len(row) > 1 for row in rows):
                sentence = rows[0][index]
                if any(row[index] != sentence for row in rows) or re.search(r"\d", sentence):
                    break
                common.append(sentence)
                for row in rows:
                    row.pop(index)
            if common:
                if index == -1:
                    common.reverse()
                output.append("Shared across all entries: " + " ".join(common))
    shared = " ".join(output)
    for number, text, _ in lines:
        if number in entries and shared:
            stamp, sentences = entries[number]
            reduced = stamp + " ".join(sentences)
            changes.append(Change("log", "Retain common instructions once for every timestamp",
                                  (number, number), text, shared + "\n" + reduced))
            text = reduced
        output.append(text)
    text = "\n".join(output)
    trimmed = text.strip("\n")
    if trimmed != text:
        changes.append(Change("boundary", "Trim blank lines around section content",
                              (lines[0][0], lines[-1][0]), text, trimmed))
    return trimmed


def _clean(doc: Document, links: dict[str, set[str]], as_of: date) -> CleanDocument:
    """Build sections using explicit replacement links and source headings.

    Args:
        doc: Validated original.
        links: Replacements keyed by document or document and section.
        as_of: Inclusive applicability date.

    Returns:
        A working copy with a separate transformation history.
    """
    changes: list[Change] = []
    raw = str(doc.metadata["service"])
    service = SERVICE_ALIASES.get(raw, raw)
    if service != raw:
        changes.append(Change("alias", "Known service spelling", None, raw, service))
    lines = _layout(doc, changes)
    boundaries = [i for i, (_, line, fenced) in enumerate(lines)
                  if not fenced and _HEADING.match(line)]
    sections = []
    headings: list[str] = []
    for start, stop in zip([-1, *boundaries], [*boundaries, len(lines)]):
        if start >= 0:
            heading = lines[start][1]
            level = heading.index(" ")
            while headings and headings[-1].index(" ") >= level:
                headings.pop()
            headings.append(heading)
        body = _compact(lines[start + 1:stop], changes)
        if not body and (start < 0 or stop < len(lines) and
                         lines[stop][1].index(" ") > headings[-1].index(" ")):
            continue
        span = (lines[max(start, 0)][0], lines[stop - 1][0])
        label = headings[-1].split(" ", 1)[1].split(" | ", 1)[0] if headings else ""
        replacements = set(links.get(doc.document_id, ()))
        for heading in headings:
            code = heading.split(" ", 1)[1].split(" | ", 1)[0]
            replacements.update(links.get(f"{doc.document_id}#{code}", ()))
        status = str(doc.metadata["status"])
        # A declaration on a historical copy can describe a future transition.
        # Preserve the raw status separately from the applicable section state.
        if len(replacements) > 1:
            changes.append(Change("conflict", "Competing replacements require review",
                                  span, status, ", ".join(sorted(replacements))))
            replacements.clear()
        if "valid_through" in doc.metadata and str(doc.metadata["valid_through"]) < as_of.isoformat():
            status = "Superseded"
        elif str(doc.metadata.get("effective_from", "")) > as_of.isoformat():
            status = "Future"
        if replacements:
            changes.append(Change("supersession", "Explicit replacement at applicable scope",
                                  span, status, ", ".join(sorted(replacements))))
            status = "Superseded"
        sections.append(Section(tuple(headings), label, body, span, status,
                                tuple(sorted(replacements))))
    return CleanDocument(doc, service, tuple(sections), tuple(changes))


def clean_documents(documents: Iterable[Document], *, as_of: date | None = None) -> tuple[CleanDocument, ...]:
    """Clean a validated snapshot and link overlapping evidence without merging it.

    Args:
        documents: Loader-accepted documents with unique identities.
        as_of: Inclusive effective date, defaulting to the current UTC day.

    Returns:
        One working copy per source, in input order. No storage or network I/O.
    """
    originals = tuple(documents)
    day = as_of or datetime.now(UTC).date()
    by_id = {doc.document_id: doc for doc in originals}
    declared: dict[str, set[str]] = defaultdict(set)
    for doc in originals:
        for target in cast(list[str], doc.metadata.get("supersedes", [])):
            declared[target].add(doc.document_id)
        if doc.metadata.get("superseded_by"):
            declared[doc.document_id].add(str(doc.metadata["superseded_by"]))

    links: dict[str, set[str]] = defaultdict(set)
    issues: dict[str, list[Change]] = defaultdict(list)
    for target, replacements in declared.items():
        identity = target.partition("#")[0]
        original = by_id.get(identity)
        for replacement in sorted(replacements):
            candidate = by_id.get(replacement)
            reason = ""
            if not candidate or not original:
                reason = "Missing replacement or target"
            elif candidate.document_type != "runbook" or candidate.metadata["status"] != "Approved":
                reason = "Replacement lacks change authority"
            elif (SERVICE_ALIASES.get(str(candidate.metadata["service"]), candidate.metadata["service"])
                  != SERVICE_ALIASES.get(str(original.metadata["service"]), original.metadata["service"])):
                reason = "Replacement service differs"
            elif (str(candidate.metadata.get("effective_from", candidate.metadata["created"])) > day.isoformat()
                  or str(candidate.metadata.get("valid_through", "9999-12-31")) < day.isoformat()):
                reason = "Replacement outside effective dates"
            elif identity in declared.get(replacement, set()):
                reason = "Contradictory replacement declarations"
            else:
                links[target].add(replacement)
            if reason:
                issues[identity if original else replacement].append(
                    Change("unresolved", reason, None, target, replacement))

    corpus = [_clean(doc, links, day) for doc in originals]
    # Four-word shingles expose copied paragraphs even with changed instructions.
    # Compare both directions and retain every occurrence, including exact copies.
    features = {}
    for i, item in enumerate(corpus):
        for j, section in enumerate(item.sections):
            words = section.body.casefold().split()
            features[i, j] = {tuple(words[k:k + 4]) for k in range(len(words) - 3)}
    matches = defaultdict(list)
    for a, b in combinations(features, 2):
        left = corpus[a[0]].sections[a[1]]
        right = corpus[b[0]].sections[b[1]]
        exact = left.body == right.body and left.headings[-1:] == right.headings[-1:]
        shared = len(features[a] & features[b])
        if exact or (shared >= 5 and shared >= 0.5 * min(len(features[a]), len(features[b]))):
            for origin, other in ((a, b), (b, a)):
                peer = corpus[other[0]]
                section = peer.sections[other[1]]
                ref = f"{peer.source.document_id}#{section.label}"
                matches[origin].append(("exact" if exact else "near", ref))

    result = []
    for i, item in enumerate(corpus):
        sections = []
        changes = [*item.changes, *issues[item.source.document_id]]
        for j, section in enumerate(item.sections):
            peers = sorted(matches[i, j])
            for kind, ref in peers:
                reason = "Identical section" if kind == "exact" else "Substantial shared wording"
                changes.append(Change(kind, reason, section.span, section.label, ref))
            sections.append(replace(section, exact=tuple(r for k, r in peers if k == "exact"),
                                    near=tuple(r for k, r in peers if k == "near")))
        result.append(replace(item, sections=tuple(sections), changes=tuple(changes)))
    return tuple(result)
