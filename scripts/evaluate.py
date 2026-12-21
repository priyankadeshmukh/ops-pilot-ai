"""Run a frozen Week 2 comparison and checkpoint private results by question."""

import argparse
import fcntl
import hashlib
import json
import logging
import os
import re
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from uuid import uuid4

from src.chat_model import ChatModel
from src.embeddings import ROOT, OpenRouter, atomic_json, validate_vector
from src.knowledge_index import DEFAULT_STORE, KnowledgeIndex
from src.retrieval import MODES, Limits
from src.troubleshooting import Bounds, _GENERATE, _VERIFY, ask, reference

REFERENCE = ROOT / "docs/knowledge_base_ground_truth.md"
OUTPUT = ROOT / "data/private/week2_evaluation"
# Local scoring only. Spaces separate required sections, slashes mark alternatives.
GROUPS = (
    "PM-LG:A2 PM-LG:A3 PM-LG:A4", "TG-LG:B1 TG-LG:B2 RB-LG:A2", "TG-LG:B2",
    "RB-LG:A1 TG-LG:B3", "TG-LG:B3", "RB-QD:Q2/TG-QD:Q2",
    "RB-QD:Q4 PM-QD:Q2 PM-QD:Q3", "PM-QD:Q1 PM-QD:Q2 PM-QD:Q3",
    "TG-QD:Q1 TG-QD:Q3 RB-QD:Q3", "TG-QD:Q1 TG-QD:Q2/RB-QD:Q2 TG-QD:Q3",
    "TG-EV:E1 TG-EV:E2 TG-EV:E3 RB-EV:E2 RB-EV:E3", "TG-EV:E3 TG-EV:E4 RB-EV:E3 RB-EV:E4",
    "PM-EV:E1 PM-EV:E2 PM-EV:E3 PM-EV:E4", "TG-DR:D1 TG-DR:D2 TG-EV:E2 RB-EV:E2",
    "TG-RL:L2 PM-RL:L4 RB-RL:L2", "RB-RL:L2 RB-RL:L3 RB-RL:L4 PM-RL:L4",
    "PM-RL:L2 PM-RL:L3 RB-RL:L1 RB-RL:L4", "RB-RL:L5", "PM-DR:D2 RB-DR:D2 RB-LG:A2",
    "TG-DR:D2 RB-DR:D3", "TG-DR:D3 RB-DR:D3", "", "TG-LG:B2 TG-LG:B3 RB-RL:L5",
    "TG-QD:Q3 TG-QD:Q5",
)


def questions() -> list[str]:
    """Return only the question column. Reject missing, repeated or reordered rows."""
    rows = re.findall(r"^\| (\d\d) \| ([^|\n]+) \|", REFERENCE.read_text(), re.M)
    if [int(n) for n, _ in rows] != list(range(1, len(GROUPS) + 1)):
        raise ValueError("Unexpected question list")
    return [q for _, q in rows]


def score(number: int, refs: list[str], k: int = 5) -> dict:
    """Measure distinct section evidence in the first k positions.

    Args:
        number: One-based reviewer row.
        refs: Ranked literal references, including any repeated chunks.
        k: Fixed precision denominator, even for shorter results.

    Returns:
        Empty mapping for no relevant evidence, otherwise counts and ratios.
    """
    groups = [set(g.split("/")) for g in GROUPS[number - 1].split()]
    if not groups:
        return {}
    seen = set()
    reciprocal = 0.0
    for rank, ref in enumerate(refs[:k], 1):
        for i, group in enumerate(groups):
            if ref.replace(" ", ":") in group:
                seen.add(i)
                reciprocal = reciprocal or 1 / rank
                break
    return dict(found=len(seen), required=len(groups), precision=len(seen) / k,
                recall=len(seen) / len(groups), rr=reciprocal)


def digest(path: Path) -> str:
    """Return the exact file fingerprint for drift detection."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def freeze(index: KnowledgeIndex, model: ChatModel, folder: Path) -> dict:
    """Bind this run to the published records, sources, settings and rubric.

    Args:
        index: Existing snapshot with a matching embedding configuration.
        model: Frozen generation and verification adapter.
        folder: Private checkpoint directory.

    Returns:
        Baseline descriptor containing no source text or credentials.

    Raises:
        ValueError: If any input differs on resume or from the index.
    """
    base = ROOT / "data/knowledge_base"
    hashes = {str(p.relative_to(base)): digest(p) for p in base.rglob("*.md")}
    with index.reader() as snap:
        if hashes != snap.manifest["sources"]:
            raise ValueError("Source drift")
        frozen = dict(revision=snap.revision, manifest=digest(index.path), sources=hashes,
                      chunks=sorted(r["chunk_id"] for r in snap.manifest["records"].values()),
                      embedding=index.adapter.config, model=model.model, endpoint=model.endpoint,
                      limits=asdict(Limits()), bounds=asdict(Bounds()), retries=0, temperature=0,
                      prompts=[hashlib.sha256(p.encode()).hexdigest() for p in (_GENERATE, _VERIFY)],
                      code={p.name: digest(p) for p in [*sorted((ROOT / "src").glob("*.py")),
                                                        Path(__file__), REFERENCE, ROOT / "uv.lock"]})
    path = folder / "baseline.json"
    if path.exists():
        if json.loads(path.read_text()) != frozen:
            raise ValueError("Frozen evaluation changed")
    else:
        atomic_json(path, frozen)
    return frozen


@dataclass
class Replay(OpenRouter):
    """Serve exactly one approved question vector to the normal dense path."""

    question: str = field(default="", repr=False)
    vector: list[float] = field(default_factory=list, repr=False)

    def embed(self, texts: list[str], ledger: Path, correlation_id: str) -> list[list[float]]:
        """Return the previously charged vector or refuse any other input."""
        if texts != [self.question]:
            raise ValueError("Unexpected embedding input")
        validate_vector(self.vector)
        return [self.vector]


class Trace(logging.Handler):
    """Check application log fields and collect only safe correlation events."""

    def __init__(self, secrets: list[str]) -> None:
        """Initialise a per-run allowlist check without retaining log records."""
        super().__init__()
        self.secrets = secrets
        self.events: list[dict] = []
        self.standard = set(vars(logging.makeLogRecord({}))) | {"message", "asctime"}
        self.allowed = set(("correlation_id revision mode chunk_id rank score dense_rank dense_score "
                            "bm25_rank bm25_score decision selected_rank stage model outcome input_tokens "
                            "output_tokens cost estimated latency_ms validation context_ids tokens").split())

    def emit(self, record: logging.LogRecord) -> None:
        """Reject unrecognised fields or sensitive values before saving events."""
        extras = {k: v for k, v in vars(record).items() if k not in self.standard}
        if (not extras.keys() <= self.allowed or record.exc_info or record.args
                or not re.fullmatch("[a-z_]+", str(record.msg))
                or any(s and s in str(vars(record)) for s in self.secrets)):
            raise ValueError("Unsafe event")
        self.events.append(dict(event=record.msg, **extras))


def run(folder: Path, index: KnowledgeIndex, model: ChatModel) -> None:
    """Resume missing turns serially with shared vectors and private checkpoints.

    Args:
        folder: Dedicated local result directory for this experiment.
        index: Published index or an isolated offline fixture.
        model: Authorised adapter with retries disabled.

    Raises:
        ValueError: On drift, unsafe logging or an incomplete prior dispatch.
    """
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    lock = (folder / "run.lock").open("a")
    with lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        baseline = freeze(index, model, folder)
        rows = questions()
        # One call per question vector and at most two chat stages per arm.
        # Both adapters reserve $1/M input bytes and chat reserves $4/M output.
        bounds = Bounds()
        ceiling = sum(len(q.encode()) + 32 for q in rows)
        ceiling += len(rows) * len(MODES) * (2 * bounds.context + 3 * (bounds.output + 128))
        if ceiling > 2_520_000 or model.retries:
            raise ValueError("Outside authorised spending bounds")
        trace = Trace([model.key, index.adapter.key, *rows])
        loggers = [logging.getLogger("src." + name) for name in
                   ("embeddings", "retrieval", "troubleshooting", "chat_model")]
        levels = {logger: logger.level for logger in loggers}
        for logger in loggers:
            logger.setLevel(logging.INFO)
            logger.addHandler(trace)
        try:
            for number, question in enumerate(rows, 1):
                evaluate_question(folder, index, model, baseline, trace, number, question)
        finally:
            for logger in loggers:
                logger.removeHandler(trace)
                logger.setLevel(levels[logger])


def evaluate_question(folder: Path, index: KnowledgeIndex, model: ChatModel,
                      baseline: dict, trace: Trace, number: int, question: str) -> None:
    """Checkpoint one vector and each independent mode, without resending completed work.

    Args:
        folder: Run directory under the exclusive evaluation lock.
        index: Active knowledge snapshot and shared expenditure ledger.
        model: Chat client for both answer stages.
        baseline: Frozen configuration descriptor.
        trace: Safe in-memory event collector.
        number: Reviewer row for local scoring only.
        question: Authorised synthetic question, without evidence labels or answers.

    Raises:
        ValueError: On inconsistent snapshot or incomplete prior charge.
    """
    prefix = f"Q{number:02d}"
    vector_file = folder / f"{prefix}-embedding.json"
    pending = folder / "pending.json"
    if pending.exists():
        item = json.loads(pending.read_text())
        if not (folder / item["file"]).exists():
            raise ValueError("Interrupted charge requires reconciliation")
        pending.unlink()
    if not vector_file.exists():
        correlation = uuid4().hex
        atomic_json(pending, {"file": vector_file.name, "correlation": correlation})
        adapter = replace(index.adapter, retries=0)
        with index.reader() as snapshot, (index.directory / "spend.lock").open("a") as spend:
            if snapshot.revision != baseline["revision"]:
                raise ValueError("Revision drift")
            fcntl.flock(spend, fcntl.LOCK_EX)
            vector, = adapter.embed([question], index.directory / "spend.json", correlation)
        atomic_json(vector_file, dict(vector=vector, correlation=correlation,
                                      events=[asdict(e) for e in adapter.attempts]))
        pending.unlink()
    saved = json.loads(vector_file.read_text())
    replay = Replay(index.adapter.model, index.adapter.key, question=question, vector=saved["vector"])
    reader = KnowledgeIndex(replay, index.directory)
    for mode in MODES:
        path = folder / f"{prefix}-{mode}.json"
        if path.exists():
            continue
        if digest(index.path) != baseline["manifest"]:
            raise ValueError("Revision drift")
        trace.events.clear()
        atomic_json(pending, {"file": path.name})
        turn = ask(reader, model, question, authorised_synthetic=True, mode=mode)
        candidates = [e for e in trace.events if e["event"] == "candidate"]
        if any(e["revision"] != baseline["revision"] for e in candidates):
            raise ValueError("Unexpected retrieval revision")
        refs = [reference(h) for h in turn.evidence]
        result = dict(number=number, mode=mode, state=turn.state, validation=turn.validation,
                      answer=turn.answer, correlation=turn.correlation, refs=refs,
                      chunks=[h.chunk_id for h in turn.evidence], scores=score(number, refs),
                      embedding=saved["correlation"] if mode != "bm25" else None,
                      service_ms=turn.elapsed_ms, retrieval_ms=turn.retrieval_ms,
                      events=[asdict(e) for e in turn.events], trace=trace.events)
        atomic_json(path, result)
        pending.unlink()
        print(prefix, mode, turn.state, turn.validation, flush=True)
        if turn.state == "error":
            raise ValueError("Inspect failed turn before continuing")


def main() -> None:
    """Require explicit live authorisation before using the published provider."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", required=True,
                        help="Use only after approval of synthetic requests and expenditure.")
    parser.parse_args()
    os.umask(0o077)
    model = replace(ChatModel.configured(), retries=0)
    model.validate()
    index = KnowledgeIndex(replace(OpenRouter.configured(), retries=0), DEFAULT_STORE)
    run(OUTPUT, index, model)


if __name__ == "__main__":
    main()
