"""Run or inspect local knowledge ingestion without starting Streamlit."""

import argparse
import json
import logging
import math
import time

from src.embeddings import LOGGER, IndexFailure, OpenRouter
from src.knowledge_index import KnowledgeIndex


def inspect_index(index: KnowledgeIndex) -> dict:
    """Verify the published snapshot and report aggregate counts only.

    Args:
        index: Freshly opened index with the expected model configuration.

    Returns:
        Revision, verified record counts, dimensions and spending.

    Raises:
        IndexFailure: If stored IDs, metadata or keyword rows diverge.
    """
    with index.reader() as snapshot:
        rows = snapshot.collection.get(include=["documents", "metadatas", "embeddings"])
        config = snapshot.manifest["config"]
        required = {"document_id", "document_type", "source_path", "source_system", "section",
                    "source_span", "version", "service", "document_status", "section_status",
                    "last_updated", "content_hash", "ingestion_timestamp", "access_scope"}
        if set(rows["ids"]) != set(snapshot.ids):
            raise IndexFailure("unexpected_storage_ids")
        vectors = {}
        for key, text, meta, vector in zip(rows["ids"], rows["documents"], rows["metadatas"],
                                           rows["embeddings"], strict=True):
            if (not required <= meta.keys() or meta["embedding_model"] != config["model"]
                    or meta["chunk_id"] != snapshot.manifest["records"][key]["chunk_id"]
                    or len(vector) != config["dimensions"]):
                raise IndexFailure("metadata_mismatch")
            if vectors.setdefault(text, vector.tobytes()) != vector.tobytes():
                raise IndexFailure("inconsistent_duplicate_vectors")
        ledger = index.directory / "spend.json"
        return dict(revision=snapshot.revision, published_at=snapshot.manifest["published_at"],
                    sources=len(snapshot.manifest["sources"]), records=len(snapshot.ids),
                    unique_texts=len(vectors), unique_vectors=len(set(vectors.values())),
                    dimensions=config["dimensions"], model=config["model"],
                    bm25_records=snapshot.bm25.corpus_size if snapshot.bm25 else 0,
                    ids_match=True, metadata_verified=True,
                    accounted_usd=float(ledger.read_text()) if ledger.exists() else 0,
                    **index.freshness(snapshot.revision))


def main() -> int:
    """Run once or periodically, exposing only safe summaries and error codes.

    Returns:
        Zero on success, one for failed one-shot operations.
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["refresh", "inspect", "schedule"])
    parser.add_argument("--hours", type=float, default=24)
    parser.add_argument("--rebuild", action="store_true", help="Allow a changed embedding model")
    parser.add_argument("--retries", type=int, choices=range(4), default=1)
    parser.add_argument("--timeout", type=float, default=30, help="HTTP timeout in seconds")
    args = parser.parse_args()
    if not math.isfinite(args.hours) or args.hours <= 0:
        parser.error("Supply a positive interval")
    if not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error("Supply a positive finite timeout")
    adapter = OpenRouter.configured()
    adapter.retries = args.retries
    adapter.timeout_seconds = args.timeout
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter(
        "scan=%(correlation_id)s event=%(message)s outcome=%(outcome)s "
        "latency_ms=%(latency_ms)s tokens=%(tokens)s cost=%(cost)s"
    ))
    LOGGER.addHandler(handler)
    LOGGER.setLevel(logging.INFO)
    LOGGER.propagate = False
    index = KnowledgeIndex(adapter)
    while True:
        start = time.monotonic()
        try:
            result = (inspect_index(index) if args.action == "inspect"
                      else index.refresh(rebuild=args.rebuild))
            print(json.dumps({**result, "elapsed_ms": round((time.monotonic()-start)*1000, 2)}),
                  flush=True)
            status = 0
        except Exception as exc:
            if isinstance(exc, IndexFailure):
                code = str(exc)
            elif isinstance(exc, OSError):
                code = "filesystem_failure"
            elif isinstance(exc, (ValueError, KeyError, TypeError)):
                code = "invalid_local_data"
            else:
                code = "local_index_failure"
            logging.error("Ingestion unavailable: %s", code)
            status = 1
        if args.action != "schedule":
            return status
        time.sleep(max(1, args.hours * 3600 - (time.monotonic() - start)))


if __name__ == "__main__":
    raise SystemExit(main())
