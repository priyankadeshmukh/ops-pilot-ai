"""Bounded OpenRouter embedding batches with safe per-attempt accounting."""

import csv
import json
import logging
import math
import os
import re
import time
import unicodedata
from dataclasses import asdict, dataclass, field
from pathlib import Path

import httpx
from dotenv import dotenv_values

DIMENSIONS = 1536
ROOT = Path(__file__).resolve().parents[1]
ENDPOINT = "https://openrouter.ai/api/v1"
LOGGER = logging.getLogger(__name__)
# Per-model reservation ceilings, not quoted provider prices. A UTF-8 byte
# bounds one byte-token. Unknown models must have a reviewed allowance first.
MODEL_USD_PER_MILLION = {"openai/text-embedding-3-small": 1.0}


class IndexFailure(RuntimeError):
    """Signal a safe operational error without provider payloads or credentials."""


_CREDENTIAL = re.compile(
    r"""(?ix)
    \b(?:[\w-]+[_-])?(?:api[_\ -]?key|password|passwd|secret|token|authorization|
        private[_\ -]?key|secret[_\ -]?access[_\ -]?key|access[_\ -]?token|
        client[_\ -]?secret)["']?\s*[:=] |
    \bbearer\s+[A-Za-z0-9._~+/=-]{8,} |
    \b(?:sk-|gh[pousr]_|github_pat_|xox[baprs]-)[\w-]{8,} |
    \b(?:AKIA|ASIA)[A-Z0-9]{16}\b | -----BEGIN\ [A-Z\ ]*PRIVATE\ KEY----- |
    \b[\w+.-]+://[^\s/@:]+:[^\s/@]+@
    """)
_INCIDENT_FIELD = re.compile(r"""(?i)\b(?:incident_id|INC-\d+-\d+)["']? *[,;\t]""")
_HANDOFF = re.compile(
    r"\b(?:for|in) INC-\d+-\d+, [\w -]+, (?:open|in progress|resolved|closed), "
    r"[^,;\t]+[.!?](?:\s|$)", re.I)


def _contains_csv(text: str) -> bool:
    """Identify incident exports and tabular CSV blocks without rejecting ordinary prose.

    Args:
        text: Unsplit Markdown body or outbound passage.

    Returns:
        Whether a record, export header or repeated delimited row shape was found.
    """
    previous = {}
    for line in text.splitlines():
        if re.match(r"^\s*(?:\x60{3,}|~{3,})\s*(?:csv|tsv)\b", line, re.I):
            return True
        # Scope the exception to one narrative clause. Another ID or row
        # elsewhere on the same line must still undergo inspection.
        if _INCIDENT_FIELD.search(_HANDOFF.sub("", line)):
            return True
        for sep in (",", ";", "\t"):
            count = line.count(sep)
            if not count:
                previous.pop(sep, None)
                continue
            try:
                fields = next(csv.reader([line], delimiter=sep, skipinitialspace=True))
            except csv.Error:
                return True
            width = len(fields)
            # Recognise a full export even with nonstandard incident IDs.
            # Avoid treating adjacent punctuated sentences as a two-column table.
            compact = width >= 2 and all(len(f.split()) <= 4 for f in fields)
            if width >= 12 or (previous.get(sep) == width and (width >= 3 or compact)):
                return True
            previous[sep] = width if width >= 3 or compact else 0
    return False


def screen_embedding(text: str, key: str, correlation_id: str, *, header: str = "") -> None:
    """Reject suspect content using fixed diagnostics before any external dispatch.

    Args:
        text: Full original body or final provider input.
        key: Configured credential, checked literally and never logged.
        correlation_id: Internally generated scan or request identifier.
        header: Optional YAML front matter, where lists of incident IDs are valid.

    Raises:
        IndexFailure: For credential-like values or delimited records.
    """
    body = unicodedata.normalize("NFKC", text)
    combined = unicodedata.normalize("NFKC", header) + "\n" + body
    if (key and key in combined) or _CREDENTIAL.search(combined):
        code = "embedding_blocked_credential"
    elif _contains_csv(body):
        code = "embedding_blocked_csv"
    else:
        return
    LOGGER.warning("embedding_blocked", extra={
        "correlation_id": correlation_id, "outcome": code, "latency_ms": 0,
        "tokens": 0, "cost": 0,
    })
    raise IndexFailure(code)


@dataclass(frozen=True)
class Attempt:
    """Safe telemetry for one physical request. Missing usage remains unknown."""

    outcome: str
    latency_ms: float
    tokens: int | None
    cost: float | None


def validate_vector(values: list[float]) -> None:
    """Reject incomplete, zero, nonnumeric or nonfinite embedding vectors.

    Args:
        values: Decoded vector in provider order.

    Raises:
        IndexFailure: If the vector cannot represent valid Chroma input.
    """
    if (not isinstance(values, list) or len(values) != DIMENSIONS
            or any(type(x) not in (float, int) or not -3.4e38 <= x <= 3.4e38 for x in values)
            or not any(abs(x) >= 1e-45 for x in values)):
        raise IndexFailure("invalid_vector")


@dataclass
class OpenRouter:
    """Use one transport with explicit, bounded application-level retries.

    Attributes:
        model: Configured embedding identifier.
        key: Server-side secret excluded from representations.
        endpoint: Approved OpenRouter base URL.
        batch_size: Maximum number of inputs per request.
        retries: Additional attempts for transient failures.
        transport: Optional offline test transport.
        timeout_seconds: Positive finite HTTP operation timeout.
        attempts: Safe telemetry for the latest refresh that requested embeddings.
    """

    model: str
    key: str = field(repr=False)
    endpoint: str = ENDPOINT
    batch_size: int = 32
    retries: int = 1
    transport: httpx.BaseTransport | None = field(default=None, repr=False)
    timeout_seconds: float = 30.0
    attempts: list[Attempt] = field(default_factory=list, init=False)

    @classmethod
    def configured(cls, path: Path = ROOT / ".env") -> "OpenRouter":
        """Read local settings with process environment taking precedence.

        Args:
            path: Local dotenv file, never written.

        Returns:
            Adapter with credentials required only when sending requests.
        """
        config = {**dotenv_values(path, interpolate=False), **os.environ}
        return cls(config.get("EMBEDDING_MODEL") or "", config.get("OPENROUTER_API_KEY") or "",
                   (config.get("OPENROUTER_BASE_URL") or "").rstrip("/"))

    @property
    def config(self) -> dict[str, str | int]:
        """Validate dispatch settings independently of stored vector identity.

        Returns:
            Nonsecret vector-space identity for storage and reuse.

        Raises:
            IndexFailure: If the endpoint or request limits are unsafe.
        """
        if (self.endpoint != ENDPOINT or not self.model or self.key and self.key in self.model
                or not math.isfinite(self.timeout_seconds) or self.timeout_seconds <= 0
                or not 1 <= self.batch_size <= 64 or not 0 <= self.retries <= 3):
            raise IndexFailure("invalid_configuration")
        return {"endpoint": self.endpoint, "model": self.model, "dimensions": DIMENSIONS}

    def embed(self, texts: list[str], ledger: Path, correlation_id: str) -> list[list[float]]:
        """Embed ordered texts, reserving spend before every request.

        Args:
            texts: Nonempty passages, already unique within the refresh.
            ledger: Spend file protected by the caller's ingestion lock.
            correlation_id: Loader scan identifier for safe event logs.

        Returns:
            Validated vectors in input order.

        Raises:
            IndexFailure: For missing credentials, exhausted budget or failed batches.
        """
        if not texts:
            return []
        # Check all batches before opening the client or reserving funds.
        for text in texts:
            screen_embedding(text, self.key, correlation_id)
        if not self.key.strip():
            raise IndexFailure("missing_credentials")
        config = self.config
        vectors = []
        with httpx.Client(transport=self.transport or httpx.HTTPTransport(retries=0, trust_env=False),
                          timeout=self.timeout_seconds, follow_redirects=False, trust_env=False) as client:
            for start in range(0, len(texts), self.batch_size):
                batch = texts[start:start + self.batch_size]
                vectors.extend(self._request(client, batch, ledger, correlation_id, config))
        return vectors

    def _request(self, client: httpx.Client, batch: list[str], ledger: Path,
                 correlation_id: str, config: dict[str, str | int]) -> list[list[float]]:
        """Send one batch, including failed attempts in the persistent budget.

        Args:
            client: HTTP session without implicit retries.
            batch: Bounded text inputs.
            ledger: Atomic spend record.
            correlation_id: Scan identifier.
            config: Validated model settings.

        Returns:
            Reordered provider embeddings.

        Raises:
            IndexFailure: For unsafe output or exhausted retries or budget.
        """
        rate = MODEL_USD_PER_MILLION.get(self.model)
        if rate is None or not math.isfinite(rate) or rate <= 0:
            raise IndexFailure("unknown_model_cost")
        reserve = rate * sum(len(t.encode()) + 32 for t in batch) / 1_000_000
        for attempt in range(self.retries + 1):
            spent = float(ledger.read_text()) if ledger.exists() else 0.0
            if not 0 <= spent <= 10 - reserve:
                raise IndexFailure("budget_exceeded")
            atomic_json(ledger, spent + reserve)
            start = time.monotonic()
            tokens = cost = None
            transient = False
            try:
                response = client.post(f"{config['endpoint']}/embeddings",
                                       headers={"Authorization": f"Bearer {self.key}"},
                                       json={"model": self.model, "input": batch})
                outcome = f"http_{response.status_code}"
                transient = response.status_code in (408, 429, 500, 502, 503, 504)
                if response.is_success:
                    payload = response.json()
                    usage = payload.get("usage") or {}
                    count = usage.get("total_tokens", usage.get("prompt_tokens"))
                    price = usage.get("cost")
                    if type(count) is int and count >= 0:
                        tokens = count
                    if type(price) in (int, float) and math.isfinite(price) and price >= 0:
                        cost = price
                    vectors = self._decode(payload, len(batch))
                    outcome = "ok"
            except httpx.TransportError:
                transient = True
                outcome = "transport_failure"
            except (ValueError, TypeError, KeyError, AttributeError, OverflowError, IndexFailure):
                outcome = "invalid_response"
            event = Attempt(outcome, round((time.monotonic() - start) * 1000, 2), tokens, cost)
            self.attempts.append(event)
            LOGGER.info("embedding_request", extra={"correlation_id": correlation_id, **asdict(event)})
            if cost is not None:
                atomic_json(ledger, spent + cost)
                # A broken price assumption must stop subsequent batches.
                if cost > reserve:
                    raise IndexFailure("model_cost_exceeded")
            if outcome == "ok":
                return vectors
            if not transient or attempt == self.retries:
                raise IndexFailure(outcome)
            time.sleep(0.5 * 2**attempt)
        raise IndexFailure("retry_limit")

    def _decode(self, payload: dict, size: int) -> list[list[float]]:
        """Validate the returned model, complete index permutation and vectors.

        Args:
            payload: Parsed successful provider response.
            size: Number of requested passages.

        Returns:
            One vector per input in original order.

        Raises:
            IndexFailure: For missing, duplicate or incompatible records.
        """
        if payload.get("model") not in (self.model, self.model.partition("/")[2]):
            raise IndexFailure("model_mismatch")
        rows = payload["data"]
        if not isinstance(rows, list) or len(rows) != size:
            raise IndexFailure("incomplete_batch")
        ordered = {}
        for row in rows:
            index = row["index"]
            if type(index) is not int or not 0 <= index < size or index in ordered:
                raise IndexFailure("invalid_index")
            validate_vector(row["embedding"])
            ordered[index] = row["embedding"]
        return [ordered[i] for i in range(size)]


def atomic_json(path: Path, value: object) -> None:
    """Replace a JSON file under the ingestion lock after flushing its contents.

    Args:
        path: Destination on the same filesystem as the temporary file.
        value: JSON-serialisable object.
    """
    temporary = path.with_suffix(".tmp")
    with temporary.open("w") as handle:
        json.dump(value, handle, sort_keys=True, allow_nan=False)
        handle.flush()
        os.fsync(handle.fileno())
    temporary.replace(path)
