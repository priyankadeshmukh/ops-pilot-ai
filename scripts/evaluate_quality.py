"""Prepare or execute one quality-mode comparison using frozen question vectors."""

import argparse
import fcntl
import json
import logging
import os
from dataclasses import asdict, replace
from pathlib import Path

from scripts.evaluate import (OUTPUT, ChatModel, KnowledgeIndex, OpenRouter, Replay,
                              Trace, atomic_json, digest, freeze, questions, score)
from src.embeddings import validate_vector
from src.troubleshooting import ask, reference

CYCLE = OUTPUT.parent / "week2_quality_cycle"


class DraftBoundary(ChatModel):
    """Record the pre-generation decision without constructing an HTTP request."""

    def complete(self, messages: list[dict[str, str]], **kwargs: object) -> dict:
        """Stop before generation. An offline boundary is never an evaluated answer."""
        return {"state": "insufficient"}


def prepare(folder: Path, index: KnowledgeIndex, model: ChatModel) -> list[dict]:
    """Check source, model, prompt and frozen-vector identities before dispatch.

    Args:
        folder: Separate cycle directory.
        index: Published index with original embedding configuration.
        model: Same chat model, with retries disabled.

    Returns:
        Cached embeddings in the original question order.

    Raises:
        ValueError: If a comparison input changed or the run would exceed its cap.
    """
    original = json.loads((OUTPUT / "baseline.json").read_text())
    current = freeze(index, model, folder)
    for key in ("revision", "manifest", "sources", "chunks", "embedding", "model",
                "endpoint", "limits", "bounds", "temperature", "retries"):
        if current[key] != original[key]:
            raise ValueError("Comparison inputs changed")
    for name in ("evaluate.py", "knowledge_base_ground_truth.md", "uv.lock"):
        if current["code"][name] != original["code"][name]:
            raise ValueError("Scoring, questions or dependencies changed")
    bounds = current["bounds"]
    maximum = len(questions()) * (2 * bounds["context"] + 3 * (bounds["output"] + 128))
    if model.retries or maximum > 630_000:
        raise ValueError("Outside quality-cycle spending bounds")
    records = []
    hashes = {"runner": digest(Path(__file__))}
    for i in range(1, len(questions()) + 1):
        path = OUTPUT / f"Q{i:02d}-embedding.json"
        vector = json.loads(path.read_text())
        prior = json.loads((OUTPUT / f"Q{i:02d}-quality.json").read_text())
        if vector["correlation"] != prior["embedding"] or prior["number"] != i:
            raise ValueError("Unmatched cached query")
        validate_vector(vector["vector"])
        records.append(vector)
        hashes[path.name] = digest(path)
    seal = folder / "inputs.json"
    if not seal.exists():
        atomic_json(seal, hashes)
    if hashes != json.loads(seal.read_text()):
        raise ValueError("Quality inputs drifted")
    return records


def run(live: bool = False) -> None:
    """Run offline by default. With approval, resume missing live turns only.

    Args:
        live: Authorise at most one generation and one verification per turn.

    Raises:
        ValueError: On drift, missing preflight, failed turn or unresolved charge.
    """
    CYCLE.mkdir(mode=0o700, exist_ok=True)
    model = replace(ChatModel.configured(), retries=0) if live else DraftBoundary(
        "offline-only", retries=0)
    model.validate()
    adapter = OpenRouter.configured() if live else OpenRouter(
        json.loads((OUTPUT / "baseline.json").read_text())["embedding"]["model"], "offline-only")
    index = KnowledgeIndex(adapter)
    with (CYCLE / "run.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if live and not (CYCLE / "ready.json").exists():
            raise ValueError("Complete offline preparation first")
        vectors = prepare(CYCLE, index, model)
        folder = CYCLE / ("live" if live else "offline")
        folder.mkdir(mode=0o700, exist_ok=True)
        trace = Trace([model.key, adapter.key, *questions()])
        logger = logging.getLogger("src")
        level = logger.level
        logger.setLevel(logging.INFO)
        logger.addHandler(trace)
        try:
            for i, (question, cached) in enumerate(zip(questions(), vectors, strict=True), 1):
                reader = KnowledgeIndex(Replay(adapter.model, adapter.key,
                                               question=question, vector=cached["vector"]))
                checkpoint(folder, i, question, cached["correlation"], reader, model, trace)
        finally:
            logger.removeHandler(trace)
            logger.setLevel(level)
        if not live:
            atomic_json(CYCLE / "ready.json", {"questions": len(vectors)})


def checkpoint(folder: Path, number: int, question: str, embedding: str,
               index: KnowledgeIndex, model: ChatModel, trace: Trace) -> None:
    """Persist a single turn and safe events without altering baseline results.

    Args:
        folder: Offline or live destination.
        number: Local scoring index.
        question: Isolated question text.
        embedding: Original request correlation ID.
        index: Vector replay reader.
        model: Approved client or offline boundary.
        trace: Redacted event collector.

    Raises:
        ValueError: On interrupted spending, revision drift or failed request.
    """
    path = folder / f"Q{number:02d}-quality.json"
    pending = folder / "pending.json"
    if pending.exists():
        if not (folder / json.loads(pending.read_text())["file"]).is_file():
            raise ValueError("Reconcile interrupted turn before continuing")
        pending.unlink()
    if path.exists():
        return
    baseline = json.loads((CYCLE / "baseline.json").read_text())
    if digest(index.path) != baseline["manifest"]:
        raise ValueError("Index changed during evaluation")
    atomic_json(pending, {"file": path.name})
    trace.events.clear()
    turn = ask(index, model, question, authorised_synthetic=True, mode="quality")
    if any(e.get("revision", baseline["revision"]) != baseline["revision"] for e in trace.events):
        raise ValueError("Unexpected revision")
    refs = [reference(h) for h in turn.evidence]
    boundary = isinstance(model, DraftBoundary) and turn.validation == "model_insufficient"
    state = "draft_boundary" if boundary else turn.state
    atomic_json(path, dict(number=number, mode="quality", state=state,
                           answer="" if boundary else turn.answer,
                           validation="not_run" if boundary else turn.validation,
                           correlation=turn.correlation, refs=refs, scores=score(number, refs),
                           chunks=[h.chunk_id for h in turn.evidence], embedding=embedding,
                           service_ms=turn.elapsed_ms, retrieval_ms=turn.retrieval_ms,
                           events=[asdict(e) for e in turn.events], trace=trace.events))
    pending.unlink()
    print(path.stem, state, flush=True)
    if turn.state == "error":
        raise ValueError("Review failed turn before resuming")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Requires separate spending approval.")
    os.umask(0o077)
    run(parser.parse_args().live)
