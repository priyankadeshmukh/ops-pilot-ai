"""Inspect three synthetic quality turns in memory without persisting model output."""

import argparse
import json
from dataclasses import dataclass, field
from pathlib import Path
from tempfile import TemporaryDirectory

from pydantic import ValidationError

from scripts.evaluate import ChatModel, KnowledgeIndex, OUTPUT, Replay, questions
from scripts.evaluate_quality import DraftBoundary, prepare
from src import troubleshooting as chat
CASES = (6, 8, 12)


@dataclass(frozen=True)
class Probe(ChatModel):
    """Capture decoded responses only for the lifetime of one diagnostic turn."""

    replies: dict = field(default_factory=dict, repr=False)

    def complete(self, messages: list[dict[str, str]], **kwargs: object) -> dict:
        """Forward each production stage once and keep its result out of logs.

        Args:
            messages: Production prompt for this stage.
            **kwargs: Unmodified adapter arguments including stage and spending ledger.

        Returns:
            The original response for normal validation.

        Raises:
            ValueError: For unexpected or repeated stages.
        """
        stage = kwargs["stage"]
        if stage not in ("generation", "verification") or stage in self.replies:
            raise ValueError("Unexpected diagnostic stage")
        reply = super().complete(messages, **kwargs)
        self.replies[stage] = reply
        return reply


def inspect_turn(turn: chat.Turn, replies: dict) -> dict:
    """Report the actual gate and resolved citations without retaining draft prose.

    Args:
        turn: Production result with the packed synthetic passages.
        replies: Transient decoded generation and optional verification responses.

    Returns:
        Safe field paths, rule codes and positions in trusted source passages.
        Never include arbitrary field names, validation messages or model values.
    """
    hits = turn.evidence
    refs = [chat.reference(h) for h in hits]
    report = {"gate": turn.validation, "refs": refs, "ms": turn.elapsed_ms,
              "requests": len(turn.events), "usd": sum(e.cost for e in turn.events),
              "events": [e.outcome for e in turn.events]}
    if "generation" not in replies:
        return report
    raw = replies["generation"]
    report["state"] = turn.state
    report["generated"] = turn.state == "answer" and turn.validation == "verified"
    report["released_refs"] = [chat.reference(h) for h in turn.cited]
    try:
        draft = chat.Draft.model_validate(raw)
    except ValidationError as exc:
        known = {"state", "answer", "need", "evidence_ids"}
        report["schema"] = [
            {"path": [p if isinstance(p, int) or p in known else "*" for p in err["loc"]],
             "error": err["type"]}
            for err in exc.errors(include_input=False, include_context=False, include_url=False)
        ][:16]
        return report

    resolved = chat.resolve(draft.evidence_ids, hits)
    report["requested_count"] = len(draft.evidence_ids)
    report["resolved_refs"] = [chat.reference(h) for h in resolved]
    verdict = replies.get("verification")
    if isinstance(verdict, dict):
        for field_name in ("supported", "complete"):
            if type(verdict.get(field_name)) is bool:
                report[field_name] = verdict[field_name]
    return report


def run(live: bool = False) -> None:
    """Check frozen contexts offline or diagnose one approved three-question run.

    Args:
        live: Explicit permission to use up to six chat calls without retries.

    Raises:
        ValueError: If a frozen input, context or spending bound changes.
    """
    base = json.loads((OUTPUT / "baseline.json").read_text())
    client = ChatModel.configured() if live else DraftBoundary("offline-only")
    adapter = Replay(base["embedding"]["model"], "offline-only")
    bounds = chat.Bounds()
    if len(CASES) * (2 * bounds.context + 3 * (bounds.output + 128)) > 80000:
        raise ValueError("Diagnostic budget exceeded")
    with TemporaryDirectory() as folder:
        vectors = prepare(Path(folder), KnowledgeIndex(adapter),
                          DraftBoundary("offline-only", model=client.model,
                                        endpoint=client.endpoint, retries=0))
    for number in CASES:
        question = questions()[number - 1]
        index = KnowledgeIndex(Replay(adapter.model, adapter.key, question=question,
                                      vector=vectors[number - 1]["vector"]))
        boundary = DraftBoundary("offline-only", retries=0)
        preview = chat.ask(index, boundary, question, authorised_synthetic=True)
        prior = json.loads((OUTPUT.parent / "week2_validation_smoke" /
                            f"Q{number:02d}-quality.json").read_text())
        if ([h.chunk_id for h in preview.evidence] != prior["chunks"]
                or preview.validation != "model_insufficient"):
            raise ValueError("Diagnostic context drift")
        if not live:
            print(number, "offline", len(preview.evidence))
            continue
        probe = Probe(client.key, client.model, client.endpoint, retries=0)
        try:
            turn = chat.ask(index, probe, question, authorised_synthetic=True)
            print(number, json.dumps(inspect_turn(turn, probe.replies)), flush=True)
        finally:
            probe.replies.clear()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Requires explicit paid approval")
    try:
        run(parser.parse_args().live)
    except Exception:
        raise SystemExit("Diagnostic stopped. No error payload retained.") from None
