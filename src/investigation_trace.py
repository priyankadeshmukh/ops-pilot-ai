"""Project local investigation activity into content-free UI telemetry."""

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from src.embeddings import MODEL_USD_PER_MILLION, OpenRouter


@dataclass(kw_only=True)
class MeteredRouter(OpenRouter):
    """Share only a per-investigation event sink across retrieval's adapter copies."""

    events: list[dict] = field(repr=False)
    remaining: Callable[[], float] = field(repr=False)

    def embed(self, texts: list[str], ledger: Path, correlation_id: str) -> list[list[float]]:
        """Observe the single bounded query batch, including failed retries.

        Args:
            texts: One screened query supplied by dense retrieval.
            ledger: Locked shared expenditure file.
            correlation_id: Retrieval identifier.

        Returns:
            Unmodified vectors from the existing adapter.

        Raises:
            IndexFailure: Propagated unchanged after recording available usage.
        """
        # Retrieval may have waited on a blocking index or ledger lock.
        self.timeout_seconds = min(self.timeout_seconds, self.remaining())
        try:
            return super().embed(texts, ledger, correlation_id)
        finally:
            # The adapter records physical attempts even if retrieval cannot
            # return a Run. Never infer charges by differencing a shared ledger.
            for attempt in self.attempts:
                reserve = MODEL_USD_PER_MILLION[self.model] * sum(
                    len(text.encode()) + 32 for text in texts) / 1_000_000
                self.events.append({"event": "embedding", "status": attempt.outcome,
                                    "duration_ms": attempt.latency_ms, "tokens": attempt.tokens,
                                    "reserved_usd": reserve, "actual_usd": attempt.cost})


def project(trace_id: str, events: list[dict], outcome: str, reason: str,
            elapsed_ms: float, reserved_tokens: int) -> dict:
    """Summarise trusted, content-free events across authorised continuations.

    Args:
        trace_id: Random display reference independent of the private thread ID.
        events: Local structured events excluding arguments and model call IDs.
        outcome: Validated graph disposition.
        reason: Application diagnostic code or empty string.
        elapsed_ms: Cumulative active time.
        reserved_tokens: Conservative allowance debited across calls.

    Returns:
        JSON-ready trace. Unknown costs are retained estimates, never actuals.
    """
    chat = [e for e in events if e["event"] == "model"]
    embeddings = [e for e in events if e["event"] == "embedding"]
    requests = chat + embeddings
    return {
        "trace_id": trace_id, "outcome": outcome, "diagnostic": reason,
        "active_ms": elapsed_ms, "model_requests": len(chat),
        "embedding_requests": len(embeddings), "reserved_tokens": reserved_tokens,
        "input_tokens": sum(e["input_tokens"] or 0 for e in chat),
        "output_tokens": sum(e["output_tokens"] or 0 for e in chat),
        "embedding_tokens": sum(e["tokens"] or 0 for e in embeddings),
        "missing_token_reports": sum(e["input_tokens"] is None or e["output_tokens"] is None
                                     for e in chat) + sum(e["tokens"] is None for e in embeddings),
        "reserved_usd": sum(e["reserved_usd"] for e in requests),
        "reported_usd": sum(e["actual_usd"] for e in requests if e["actual_usd"] is not None),
        "estimated_usd": sum(e["reserved_usd"] for e in requests if e["actual_usd"] is None),
        "events": [*events, {"event": "outcome", "status": outcome, "diagnostic": reason}],
    }
