"""Send bounded OpenRouter chat requests against the shared ingestion budget."""

import fcntl
import json
import logging
import math
import os
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Literal

import httpx
from dotenv import dotenv_values

from src.embeddings import ENDPOINT, ROOT, IndexFailure, atomic_json

MODEL = "openai/gpt-4.1-mini"
LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class Usage:
    """Content-free accounting for one physical chat request.

    Attributes:
        stage: Generation or verification.
        model: Validated model identifier.
        outcome: Safe result category.
        input_tokens: Provider prompt usage, if reported.
        output_tokens: Provider completion usage, if reported.
        cost: Reported USD or retained reservation when estimated.
        estimated: Whether the charge is a conservative upper estimate.
        latency_ms: Elapsed HTTP time in milliseconds.
    """

    stage: str
    model: str
    outcome: str
    input_tokens: int | None
    output_tokens: int | None
    cost: float
    estimated: bool
    latency_ms: float


def token_bound(messages: list[dict[str, str]]) -> int:
    """Return a conservative byte-token bound including message framing.

    Args:
        messages: Plain text chat messages without tools or attachments.

    Returns:
        UTF-8 byte count plus framing headroom, avoiding tokenizer downloads.
    """
    return 32 + sum(len(m["content"].encode()) + 32 for m in messages)


@dataclass(frozen=True)
class ChatModel:
    """OpenRouter JSON chat client with bounded retries and no redirect following.

    Attributes:
        key: Server-only credential excluded from representations.
        model: Model with a reviewed reservation ceiling.
        endpoint: Approved OpenRouter base URL.
        retries: Additional transient attempts, at most two.
        timeout: HTTP operation timeout in seconds.
        transport: Optional offline test transport.
    """

    key: str = field(repr=False)
    model: str = MODEL
    endpoint: str = ENDPOINT
    retries: int = 1
    timeout: float = 15.0
    transport: httpx.BaseTransport | None = field(default=None, repr=False)

    @classmethod
    def configured(cls, path: Path = ROOT / ".env") -> "ChatModel":
        """Read server settings with process variables taking precedence.

        Args:
            path: Private dotenv file. Interpolation is disabled.

        Returns:
            A client that validates configuration before dispatch.
        """
        env = {**dotenv_values(path, interpolate=False), **os.environ}
        return cls(env.get("OPENROUTER_API_KEY") or "", env.get("LLM_MODEL") or "",
                   (env.get("OPENROUTER_BASE_URL") or "").rstrip("/"))

    def validate(self) -> None:
        """Reject missing keys, unsupported models and unsafe transport settings.

        Raises:
            IndexFailure: If dispatch is not permitted.
        """
        if (not self.key.strip() or self.model != MODEL or self.endpoint != ENDPOINT
                or not math.isfinite(self.timeout) or self.timeout <= 0
                or type(self.retries) is not int or not 0 <= self.retries <= 2):
            raise IndexFailure("invalid_chat_configuration")

    def complete(self, messages: list[dict[str, str]], *, stage: Literal["generation", "verification"],
                 directory: Path, correlation: str, max_tokens: int, events: list[Usage],
                 authorised_synthetic: bool) -> dict:
        """Request one JSON response and account for each attempt before returning.

        Args:
            messages: Trusted instructions and separately encoded synthetic data.
            stage: Purpose of the call.
            directory: Existing knowledge index directory with shared spend ledger.
            correlation: Retrieval correlation ID.
            max_tokens: Positive output allowance, at most 2,048 tokens.
            events: Per-turn usage accumulator, including failures.
            authorised_synthetic: Explicit caller consent for outbound data.

        Returns:
            Parsed response object without transport metadata.

        Raises:
            IndexFailure: For unsafe input, unavailable budget or provider failure.
            OSError: If the local ledger cannot be accessed.
        """
        self.validate()
        if authorised_synthetic is not True or not 1 <= max_tokens <= 2048:
            raise IndexFailure("chat_not_authorised")
        # Local safety ceilings for this model, in USD per million tokens.
        # Missing usage stays reserved, including if the process exits mid-call.
        reserve = (token_bound(messages) * 1.0 + max_tokens * 4.0) / 1_000_000
        ledger = directory / "spend.json"
        payload = {"model": self.model, "messages": messages, "temperature": 0,
                   "max_tokens": max_tokens, "response_format": {"type": "json_object"}}
        with httpx.Client(transport=self.transport or httpx.HTTPTransport(retries=0, trust_env=False),
                          timeout=self.timeout, follow_redirects=False, trust_env=False) as client:
            for attempt in range(self.retries + 1):
                # Same lock order as retrieval. The shared index lock excludes
                # ingestion writers, while spend.lock serialises other readers.
                with (directory / "index.lock").open("a") as index_lock, (
                    directory / "spend.lock"
                ).open("a") as spend_lock:
                    fcntl.flock(index_lock, fcntl.LOCK_SH)
                    fcntl.flock(spend_lock, fcntl.LOCK_EX)
                    spent = float(ledger.read_text()) if ledger.exists() else 0.0
                    if not 0 <= spent <= 10 - reserve:
                        raise IndexFailure("budget_exceeded")
                    atomic_json(ledger, spent + reserve)
                    start = time.monotonic()
                    transient = False
                    incoming = outgoing = cost = None
                    try:
                        response = client.post(f"{self.endpoint}/chat/completions", json=payload,
                                               headers={"Authorization": f"Bearer {self.key}"})
                        outcome = f"http_{response.status_code}"
                        transient = response.status_code in (408, 429, 500, 502, 503, 504)
                        if response.is_success:
                            body = response.json()
                            usage = body.get("usage") or {}
                            for name in ("prompt_tokens", "completion_tokens"):
                                count = usage.get(name)
                                if type(count) is int and count >= 0:
                                    if name == "prompt_tokens":
                                        incoming = count
                                    else:
                                        outgoing = count
                            price = usage.get("cost")
                            if type(price) in (float, int) and math.isfinite(price) and price >= 0:
                                cost = price
                            if body.get("model") != self.model or body["choices"][0]["finish_reason"] != "stop":
                                raise ValueError
                            data = json.loads(body["choices"][0]["message"]["content"])
                            if not isinstance(data, dict):
                                raise ValueError
                            outcome = "ok"
                    except httpx.TransportError:
                        outcome, transient = "transport_failure", True
                    except (ValueError, AttributeError, TypeError, KeyError, IndexError, OverflowError):
                        outcome = "invalid_response"
                    if cost is not None:
                        atomic_json(ledger, spent + cost)
                        if cost > reserve:
                            outcome = "model_cost_exceeded"
                    event = Usage(stage, self.model, outcome, incoming, outgoing,
                                  reserve if cost is None else cost, cost is None,
                                  round((time.monotonic() - start) * 1000, 2))
                    events.append(event)
                    LOGGER.info("chat_request", extra={"correlation_id": correlation, **asdict(event)})
                if outcome == "ok":
                    return data
                if not transient or attempt == self.retries:
                    raise IndexFailure(outcome)
                time.sleep(0.5 * 2**attempt)
        raise IndexFailure("retry_limit")
