"""Create validated, source-specific evidence chunks without embedding or storage."""

import json
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from hashlib import sha256
from typing import cast

from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter

from src.document_cleaner import CleanDocument, Section


@dataclass(frozen=True)
class Chunk:
    """A searchable passage with an identity independent of ingestion time.

    Attributes:
        chunk_id: Digest of stable metadata including text hash and source position.
        text: Exact text to embed, including the local heading on continuations.
        metadata: Source, applicability, revision, heading path and evidence links.
    """

    chunk_id: str
    text: str = field(repr=False)
    metadata: dict[str, object] = field(repr=False)


def _hierarchy(section: Section) -> tuple[str, ...]:
    """Extract the Markdown heading path while protecting body layout.

    Args:
        section: One cleaned occurrence including its ancestor headings.

    Returns:
        Heading values ordered from the document root to the local heading.

    Raises:
        ValueError: If parsing would lose a heading or change the hierarchy.
    """
    splitter = MarkdownHeaderTextSplitter(
        headers_to_split_on=[("#" * i, f"h{i}") for i in range(1, 7)]
    )
    # LangChain strips indentation and adds hard breaks to page_content.
    # Use its header stack for metadata and slice the lossless body directly.
    parts = splitter.split_text("\n".join((*section.headings, section.body)))
    expected = tuple(h.split(" ", 1)[1] for h in section.headings)
    if not parts:
        return expected
    for part in parts:
        path = tuple(part.metadata[k] for k in sorted(part.metadata))
        if path != expected:
            raise ValueError("Markdown heading hierarchy changed during splitting")
    return path


def _passages(body: str, size: int, overlap: int) -> Iterator[tuple[int, str]]:
    """Prefer paragraph boundaries and never cut a contiguous technical token.

    Args:
        body: Cleaned section text.
        size: Positive target remaining after the heading.
        overlap: Maximum shared body characters.

    Yields:
        Zero-based body offset and corresponding exact substring.

    Raises:
        ValueError: If splitting would skip source content.
    """
    if len(body) <= size:
        yield 0, body
        return
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=size, chunk_overlap=min(overlap, size - 1),
        separators=["\n\n", "\n", " "], keep_separator=True, strip_whitespace=False,
    )
    # A table must travel with its column names even when it exceeds the target.
    # A fenced block may contain blank lines or literal Markdown syntax.
    protected = re.compile(
        r"(?ms)^(?:```.*?^```[^\n]*|~~~.*?^~~~[^\n]*|"
        r"[^\n]*\|[^\n]*\n[ |:-]*---[ |:-]*(?:\n[^\n]*\|[^\n]*)*)"
    )
    start = 0
    for block in protected.finditer(body):
        if start < block.start():
            yield from _split_range(body[start:block.start()], splitter, start, overlap)
        yield block.start(), block.group()
        start = block.end()
    if start < len(body):
        yield from _split_range(body[start:], splitter, start, overlap)


def _split_range(text: str, splitter: RecursiveCharacterTextSplitter,
                 offset: int, overlap: int) -> Iterator[tuple[int, str]]:
    """Locate overlapping splitter output in the cleaned source.

    Args:
        text: A contiguous range excluding protected blocks.
        splitter: Configured recursive splitter.
        offset: Range start in the section body.
        overlap: Upper bound on shared characters.

    Yields:
        Absolute body offsets and nonempty passages.

    Raises:
        ValueError: If returned substrings omit any non-whitespace text.
    """
    # The splitter retains every separator. A locally valid match can leave
    # the tail uncovered, so keep one predecessor per reachable end offset
    # until a complete alignment is known, including whitespace-only pieces.
    pieces = splitter.split_text(text)
    remaining = sum(map(len, pieces))
    ends = {0}
    paths: list[dict[int, int]] = []
    for piece in pieces:
        remaining -= len(piece)
        parents: dict[int, int] = {}
        for end in sorted(ends):
            lower = max(0, end - overlap, end - len(piece) + 1,
                        len(text) - remaining - len(piece))
            pos = text.find(piece, lower, end + len(piece))
            while pos >= 0:
                parents.setdefault(pos + len(piece), end)
                pos = text.find(piece, pos + 1, end + len(piece))
        paths.append(parents)
        ends = set(parents)
    end = len(text)
    if end not in ends:
        raise ValueError("Non-contiguous evidence in splitter output")
    positions = []
    for piece, parents in zip(reversed(pieces), reversed(paths), strict=True):
        positions.append(end - len(piece))
        end = parents[end]
    for piece, pos in zip(pieces, reversed(positions), strict=True):
        if not piece.strip():
            continue
        leading = len(piece) - len(piece.lstrip("\r\n"))
        yield offset + pos + leading, piece.strip("\r\n")


def _validate_source(doc: CleanDocument) -> None:
    """Check source coverage and the order of evidence within each section.

    Args:
        doc: Working copy with original bytes and transformation records.

    Raises:
        ValueError: If identity, bytes, section spans or source vocabulary disagree.
    """
    source = doc.source
    if (not source.source_path or source.metadata.get("document_id") != source.document_id
            or sha256(source.raw_bytes).hexdigest() != source.content_hash
            or not source.raw_bytes.endswith(source.content.encode()) or not doc.sections):
        raise ValueError("Missing or inconsistent source provenance")
    raw_lines = source.raw_bytes.decode("utf-8-sig").splitlines()
    removed = {c.span[0] for c in doc.changes if c.action == "boilerplate" and c.span}
    # Replay only recorded line edits, so losing a repeated condition or an
    # entire section cannot pass validation merely because its words recur.
    expected = dict(enumerate(raw_lines, 1))
    for change in doc.changes:
        if change.span and change.action in {"spacing", "heading", "table", "log"}:
            number = change.span[0]
            if expected.get(number) != change.before:
                raise ValueError("Transformation does not match source line")
            expected[number] = change.after.split("\n")[-1]
    covered: set[int] = set()
    headings = {h for s in doc.sections for h in s.headings}
    for section in doc.sections:
        first, last = section.span
        if not 1 <= first <= last <= len(raw_lines):
            raise ValueError("Invalid source span")
        numbers = range(first, last + 1)
        covered.update(numbers)
        original = "\n".join(raw_lines[i - 1] for i in numbers if i not in removed)
        cleaned = "\n".join((*section.headings, section.body))
        tokens = r"\w+(?:[.:-]\w+)*"
        if set(re.findall(tokens, original)) - set(re.findall(tokens, cleaned)):
            raise ValueError("Source terms missing from cleaned section")
        lines = iter(cleaned.splitlines())
        for number in numbers:
            if number not in removed and expected[number].strip() and expected[number] not in lines:
                raise ValueError("Missing or reordered source observation")
    first_body = source.raw_bytes[:-len(source.content.encode())].count(b"\n") + 1
    for number in range(first_body, len(raw_lines) + 1):
        if (number not in covered and number not in removed and expected[number].strip()
                and expected[number] not in headings):
            raise ValueError("Uncovered source section")


def chunk_documents(documents: Iterable[CleanDocument], *, chunk_size: int = 1100,
                    chunk_overlap: int = 120) -> tuple[Chunk, ...]:
    """Split within sections and verify coverage before returning any records.

    Args:
        documents: Cleaned source occurrences including historical evidence.
        chunk_size: Character target including the local heading. Tables, code,
            headings and indivisible tokens may exceed it to preserve evidence.
        chunk_overlap: Maximum repeated body characters, less than chunk_size.
            Paragraph boundaries can reduce actual overlap to zero.

    Returns:
        Ordered chunks with UTC ingestion time excluded from deterministic IDs.

    Raises:
        ValueError: For invalid limits, loss of evidence or duplicate identities.
    """
    if not 0 <= chunk_overlap < chunk_size:
        raise ValueError("Require 0 <= chunk_overlap < chunk_size")
    timestamp = datetime.now(UTC).isoformat()
    chunks = []
    identities = set()
    for doc in documents:
        _validate_source(doc)
        source = doc.source
        raw = source.metadata
        for section in doc.sections:
            path = _hierarchy(section)
            prefix = section.headings[-1] + "\n\n" if section.headings else ""
            budget = max(1, chunk_size - len(prefix))
            for position, (offset, passage) in enumerate(_passages(section.body, budget, chunk_overlap)):
                text = (prefix + passage).rstrip("\n")
                if not text.strip() or section.body[offset:offset + len(passage)] != passage:
                    raise ValueError("Empty or untraceable evidence")
                meta = {
                    "document_id": source.document_id, "document_type": source.document_type,
                    "title": raw["title"], "source_system": raw["source_system"],
                    "source_path": source.source_path, "source_hash": source.content_hash,
                    "section": section.label, "heading_path": path, "source_span": section.span,
                    "position": position, "body_offset": offset, "service": doc.service,
                    "raw_service": raw["service"], "owner": raw.get("owner") or None,
                    "version": raw["version"], "document_status": raw["status"],
                    "section_status": section.status, "superseded_by": section.replacements,
                    "last_updated": str(raw["last_updated"]),
                    "access_scope": raw.get("access_scope", "public_synthetic"),
                    "exact_duplicates": section.exact, "near_duplicates": section.near,
                    "content_hash": sha256(text.encode()).hexdigest(),
                }
                for key in ("created", "updated_time_utc", "effective_from", "valid_through"):
                    if key in raw:
                        meta[key] = str(raw[key])
                for key in ("related_incidents", "supersedes"):
                    if key in raw:
                        meta[key] = tuple(cast(list[str], raw[key]))
                revision = json.dumps(meta, sort_keys=True, separators=(",", ":"))
                identity = sha256(revision.encode()).hexdigest()
                if identity in identities:
                    raise ValueError("Duplicate chunk identity")
                identities.add(identity)
                meta["ingestion_timestamp"] = timestamp
                chunks.append(Chunk(identity, text, meta))
    return tuple(chunks)
