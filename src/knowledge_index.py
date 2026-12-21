"""Publish one verified Chroma and BM25 snapshot under a local filesystem lock."""

import fcntl
import json
import logging
import re
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from typing import Any

import chromadb
import numpy as np
from chromadb.config import Settings
from rank_bm25 import BM25Okapi

from src.document_chunker import Chunk, chunk_documents
from src.document_cleaner import clean_documents
from src.document_loader import LocalMarkdownConnector, SourceConnector, load_documents
from src.embeddings import ROOT, IndexFailure, OpenRouter, atomic_json, screen_embedding, validate_vector

DEFAULT_STORE = ROOT / "data/private/knowledge_index"
LOGGER = logging.getLogger(__name__)


def tokenize(text: str) -> list[str]:
    """Return case-folded terms retaining internal technical punctuation."""
    return re.findall(r"\w+(?:[./:-]\w+)*", text.casefold())


def _digest(value: object) -> str:
    """Return a stable digest of a JSON value independent of dictionary order."""
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _metadata(chunk: Chunk, model: str) -> dict:
    """Return Chroma scalars, encoding ordered provenance lists as JSON."""
    metadata = {key: json.dumps(value) if isinstance(value, tuple) else value
                for key, value in chunk.metadata.items() if value is not None}
    return {**metadata, "chunk_id": chunk.chunk_id, "embedding_model": model}


@dataclass(frozen=True)
class Snapshot:
    """Pinned active revision with BM25 row order matching the stored records.

    Attributes:
        revision: Published manifest digest.
        ids: Ordered physical IDs for Chroma and BM25.
        bm25: Keyword index, absent when the corpus is empty.
        collection: Chroma handle valid only during the reader context.
        manifest: Published provenance and hash inventory.
    """

    revision: str
    ids: tuple[str, ...]
    bm25: BM25Okapi | None
    collection: chromadb.Collection
    manifest: dict


def _read(collection: chromadb.Collection, records: dict) -> dict[str, tuple[str, list[float]]]:
    """Read and verify stored records independently of database return order.

    Args:
        collection: Open persistent collection.
        records: Expected hashes keyed by physical ID.

    Returns:
        Stored text and vector by ID.

    Raises:
        IndexFailure: If any text, metadata, ID or vector differs.
    """
    if not records:
        return {}
    rows = collection.get(ids=list(records), include=["documents", "embeddings", "metadatas"])
    if set(rows["ids"]) != set(records) or len(rows["ids"]) != len(records):
        raise IndexFailure("id_mismatch")
    result = {}
    for i, key in enumerate(rows["ids"]):
        text = rows["documents"][i]
        vector = rows["embeddings"][i].tolist()
        validate_vector(vector)
        expected = records[key]
        if (sha256(text.encode()).hexdigest() != expected["text"]
                or _digest(rows["metadatas"][i]) != expected["metadata"]
                or _vector_hash(vector) != expected["vector"]):
            raise IndexFailure("record_mismatch")
        result[key] = (text, vector)
    return result


def _vector_hash(vector: list[float]) -> str:
    """Return the digest at Chroma's persisted float32 precision."""
    return sha256(np.asarray(vector, dtype="<f4").tobytes()).hexdigest()


def _keywords(ids: tuple[str, ...], rows: dict) -> BM25Okapi | None:
    """Build BM25 exclusively from verified Chroma text in manifest order."""
    if not ids:
        return None
    terms = [tokenize(rows[key][0]) for key in ids]
    if not all(terms):
        raise IndexFailure("empty_terms")
    index = BM25Okapi(terms)
    if index.corpus_size != len(ids) or set(ids) != set(rows):
        raise IndexFailure("keyword_mismatch")
    return index


class KnowledgeIndex:
    """Serialise refreshes and pin readers to one local published revision."""

    def __init__(self, adapter: OpenRouter, directory: Path = DEFAULT_STORE) -> None:
        """Configure storage and the expected embedding space without opening it.

        Args:
            adapter: Configured embedding client.
            directory: Private directory shared by all local readers and writers.
        """
        self.adapter = adapter
        self.directory = directory
        self.path = directory / "manifest.json"
        self._cache: tuple[str, BM25Okapi | None] | None = None

    @contextmanager
    def _open(self, *, write: bool) -> Iterator[chromadb.Collection]:
        """Hold the cross-process lock for the complete Chroma client lifetime.

        Args:
            write: Use exclusive access for publication and cleanup.

        Yields:
            The single collection without a default embedding function.
        """
        self.directory.mkdir(parents=True, exist_ok=True)
        with (self.directory / "index.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX if write else fcntl.LOCK_SH)
            if not write and not self.path.exists():
                raise IndexFailure("no_published_index")
            with chromadb.PersistentClient(
                path=str(self.directory / "chroma"),
                settings=Settings(anonymized_telemetry=False),
            ) as client:
                method = client.get_or_create_collection if write else client.get_collection
                yield method("knowledge", embedding_function=None)

    def _manifest(self) -> dict:
        """Read the current revision from disk, rejecting damaged manifests."""
        if not self.path.exists():
            return {}
        try:
            data = json.loads(self.path.read_text())
            if not isinstance(data, dict):
                raise IndexFailure("invalid_manifest")
            revision = data.pop("revision")
        except (ValueError, KeyError):
            raise IndexFailure("invalid_manifest") from None
        except OSError:
            raise IndexFailure("manifest_read_failed") from None
        if revision != _digest(data):
            raise IndexFailure("manifest_mismatch")
        return dict(data, revision=revision)

    def freshness(self, revision: str) -> dict[str, Any]:
        """Read scan health under the reader lock without changing the manifest.

        Args:
            revision: Pinned revision to which the scan must belong.

        Returns:
            Last successful scan, scan-to-publication lag and 24-hour stale flag.
            Legacy indexes without a matching scan have unknown freshness.
        """
        path = self.directory / "scan.json"
        state = json.loads(path.read_text()) if path.exists() else {}
        if state.get("revision") != revision:
            return {"last_successful_scan": None, "publication_lag_seconds": None, "stale": None}
        checked = datetime.fromisoformat(state["last_successful_scan"])
        return {"last_successful_scan": checked.isoformat(),
                "publication_lag_seconds": state["publication_lag_seconds"],
                "stale": datetime.now(UTC) - checked > timedelta(hours=24)}

    @contextmanager
    def reader(self) -> Iterator[Snapshot]:
        """Pin the latest revision for one operation, including after another writer.

        Yields:
            A consistent pair. Restrict collection reads to snapshot.ids.

        Raises:
            IndexFailure: If the model or published data cannot be verified.
        """
        with self._open(write=False) as collection:
            manifest = self._manifest()
            if manifest["config"] != self.adapter.config:
                raise IndexFailure("model_mismatch")
            revision = manifest["revision"]
            ids = tuple(sorted(manifest["records"]))
            if self._cache is None or self._cache[0] != revision:
                rows = _read(collection, manifest["records"])
                self._cache = revision, _keywords(ids, rows)
            yield Snapshot(revision, ids, self._cache[1], collection, manifest)

    def refresh(self, connector: SourceConnector = LocalMarkdownConnector(),
                *, rebuild: bool = False) -> dict[str, Any]:
        """Refresh changed records, publishing only after both indexes verify.

        Args:
            connector: Independent source listing all approved documents.
            rebuild: Allow a full re-embedding when model configuration changes.

        Returns:
            Safe scan counts, revision and request usage for this run.

        Raises:
            IndexFailure: On incomplete sources, model mismatch or staging failure.
        """
        with self._open(write=True) as collection:
            previous = self._manifest()
            # Without a manifest even rollback cannot distinguish active IDs
            # from staged ones. Never allow --rebuild to bypass recovery.
            if not previous and collection.count():
                raise IndexFailure("missing_manifest_with_records")
            config = self.adapter.config
            compatible = not previous or previous["config"] == config
            if not compatible and not rebuild:
                raise IndexFailure("model_mismatch")
            prior = previous.get("sources", {})
            started = datetime.now(UTC)
            scan = load_documents(connector, prior)
            if not scan.scan_complete or any(f.severity == "error" for f in scan.findings):
                raise IndexFailure("incomplete_or_invalid_scan")
            # Check original boundaries before splitting could separate a
            # credential assignment or CSV header from the rest of its record.
            for doc in scan.documents:
                header = doc.raw_bytes.decode("utf-8-sig").removesuffix(doc.content)
                screen_embedding(doc.content, self.adapter.key, scan.correlation_id, header=header)
            # Re-evaluate cross-file links even for byte-identical neighbours.
            try:
                docs = clean_documents(scan.documents)
                chunks = chunk_documents(docs)
            except ValueError:
                LOGGER.error("evidence_validation_failed", extra={"correlation_id": scan.correlation_id})
                raise IndexFailure("evidence_validation_failed") from None
            sources = {d.source.source_path: d.source.content_hash for d in docs}
            changes = {"added": len(sources.keys() - prior.keys()),
                       "changed": sum(sources[p] != prior[p] for p in sources.keys() & prior.keys()),
                       "unchanged": sum(sources[p] == prior[p] for p in sources.keys() & prior.keys()),
                       "deleted": len(scan.confirmed_deletions)}
            history = {d.source.source_path: [
                {"action": c.action, "span": c.span, "reason": c.reason,
                 "link": c.after if c.action in ("exact", "near", "supersession", "conflict", "unresolved") else None}
                for c in d.changes] for d in docs}
            # Namespace physical records by model so a rebuild cannot overwrite
            # active vectors even when the logical chunk IDs are unchanged.
            proposed = {_digest([config, c.chunk_id]): c for c in chunks}
            old = previous.get("records", {})
            active = _read(collection, old)
            vectors = {text: vec for text, vec in active.values()} if compatible else {}
            pending = list(dict.fromkeys(c.text for c in chunks if c.text not in vectors))
            # The scheduler reuses its adapter. Retain only the most recent
            # dispatch cycle, including failed attempts, across refreshes.
            if pending:
                self.adapter.attempts.clear()
            new_vectors = self.adapter.embed(pending, self.directory / "spend.json",
                                             scan.correlation_id)
            vectors.update(zip(pending, new_vectors, strict=True))
            records = {}
            additions = []
            for key, chunk in proposed.items():
                if key in old:
                    records[key] = old[key]
                    continue
                metadata = _metadata(chunk, self.adapter.model)
                vector = vectors[chunk.text]
                records[key] = {"text": metadata["content_hash"], "metadata": _digest(metadata),
                                "vector": _vector_hash(vector), "chunk_id": chunk.chunk_id}
                additions.append((key, chunk.text, metadata, vector))
            failure = "staging_write_failed"
            try:
                for start in range(0, len(additions), 128):
                    batch = additions[start:start + 128]
                    # Upsert only inactive IDs, including leftovers after a crash.
                    collection.upsert(ids=[r[0] for r in batch], documents=[r[1] for r in batch],
                                      metadatas=[r[2] for r in batch], embeddings=[r[3] for r in batch])
                failure = "staging_verification_failed"
                rows = _read(collection, records)
                keywords = _keywords(tuple(sorted(records)), rows)
                manifest = {"config": config, "sources": sources, "records": records,
                            "transformations": history}
                # JSON canonicalisation equates in-memory span tuples with their
                # persisted lists. Audit-only revisions reuse all stored vectors.
                changed = (not previous or records != old or sources != prior or not compatible
                           or _digest(history) != _digest(previous.get("transformations")))
                if changed:
                    manifest["published_at"] = datetime.now(UTC).isoformat()
                    revision = _digest(manifest)
                    failure = "manifest_publication_failed"
                    atomic_json(self.path, dict(manifest, revision=revision))
                else:
                    revision = previous["revision"]
                self._cache = revision, keywords
            except Exception:
                self._retire(collection, set(old))
                LOGGER.error(failure, extra={"correlation_id": scan.correlation_id})
                raise IndexFailure(failure) from None
            # A health write is separate from the publication transaction.
            # Never roll back a committed revision if this sidecar write fails.
            completed = datetime.now(UTC)
            try:
                lag = ((completed - started).total_seconds() if changed
                       else self.freshness(revision)["publication_lag_seconds"])
                health = {"last_successful_scan": completed.isoformat(),
                          "publication_lag_seconds": lag}
                atomic_json(self.directory / "scan.json", dict(health, revision=revision))
            except OSError:
                LOGGER.error("scan_health_write_failed", extra={"correlation_id": scan.correlation_id})
                raise IndexFailure("scan_health_write_failed") from None
            self._retire(collection, set(records))
            events = self.adapter.attempts if pending else []
            report = dict(changes, revision=revision, published=changed, records=len(records),
                          unique_texts=len({c.text for c in chunks}), new_embeddings=len(pending),
                          requests=len(events), latency_ms=round(sum(e.latency_ms for e in events), 2),
                          tokens=sum(e.tokens for e in events) if all(e.tokens is not None for e in events) else None,
                          cost=sum(e.cost for e in events) if all(e.cost is not None for e in events) else None,
                          correlation_id=scan.correlation_id, **health)
            LOGGER.info("refresh_complete", extra=report)
            return report

    @staticmethod
    def _retire(collection: chromadb.Collection, keep: set[str]) -> None:
        """Remove inactive staging records while readers are excluded.

        Args:
            collection: Dedicated knowledge collection.
            keep: IDs pinned by the committed manifest.
        """
        try:
            stale = list(set(collection.get(include=[])["ids"]) - keep)
            for start in range(0, len(stale), 128):
                collection.delete(ids=stale[start:start + 128])
        except Exception:
            # Unreferenced IDs remain invisible and are swept next refresh.
            LOGGER.warning("cleanup_deferred")
