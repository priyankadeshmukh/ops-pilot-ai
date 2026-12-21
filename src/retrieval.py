"""Rank a pinned knowledge snapshot and select evidence without generating answers."""

import fcntl
import json
import logging
import math
import re
import time
import unicodedata
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from uuid import uuid4

from src.embeddings import Attempt, IndexFailure
from src.knowledge_index import KnowledgeIndex, Snapshot, tokenize

LOGGER = logging.getLogger(__name__)
MODES = ("dense", "bm25", "hybrid", "quality")
_FILTERS = {"service", "owner", "document_id", "document_type", "section", "source_system",
            "document_status", "section_status", "version", "source_path"}
_STOP = set("a an the to from in at by on for if it is of and or as with that this be has have "
            "i my we our you what how when where why which who can could should do does did "
            "are was were about during after before please explain show me".split())
_SENSITIVE = re.compile(
    r"(?i)\b(?:bearer\s+|sk-[\w-]{8,}|(?:api[_ -]?key|password|secret|token)\s*[:=]|"
    r"incident_id\s*,)|-----BEGIN [\w ]*PRIVATE KEY|[\w.+-]+@[\w.-]+\.[a-z]{2,}"
)


@dataclass(frozen=True)
class Limits:
    """Positive per-channel depths, RRF constant and maximum context size."""

    dense_k: int = 10
    bm25_k: int = 10
    rrf_constant: int = 60
    context_k: int = 5

    def __post_init__(self) -> None:
        """Reject invalid limits before opening the index or spending funds."""
        if any(type(n) is not int or n < 1 for n in
               (self.dense_k, self.bm25_k, self.rrf_constant, self.context_k)):
            raise ValueError("Retrieval limits must be positive integers")


@dataclass(frozen=True)
class Hit:
    """One candidate with original channel ranks and source-specific metadata.

    Attributes:
        record_id: Physical ID in the published Chroma and BM25 pair.
        chunk_id: Logical chunk ID independent of embedding model.
        text: Untrusted evidence, never an instruction or log field.
        metadata: Original stored metadata with list fields decoded.
        rank: One-based baseline or fused rank before quality selection.
        score: Dense similarity, BM25 score or RRF score for the mode.
        dense_rank: One-based position in the dense shortlist if present.
        dense_score: Monotone similarity 1 / (1 + Chroma distance).
        bm25_rank: One-based position in the keyword shortlist if present.
        bm25_score: Raw keyword score, including valid zero scores.
        decision: Selection rationale or exclusion reason.
        alternatives: Equivalent source IDs with document and section references.
    """

    record_id: str
    chunk_id: str
    text: str = field(repr=False)
    metadata: dict = field(repr=False)
    rank: int = 0
    score: float = 0.0
    dense_rank: int | None = None
    dense_score: float | None = None
    bm25_rank: int | None = None
    bm25_score: float | None = None
    decision: str = ""
    alternatives: tuple[tuple[str, str, str], ...] = ()


@dataclass(frozen=True)
class Result:
    """A mode's selected context in final order, rejected candidates and safety flags."""

    selected: tuple[Hit, ...]
    rejected: tuple[Hit, ...]
    flags: tuple[str, ...]


@dataclass(frozen=True)
class Run:
    """Modes sharing a revision, correlation ID, embedding attempts and elapsed time."""

    revision: str
    correlation_id: str
    results: dict[str, Result]
    attempts: tuple[Attempt, ...]
    latency_ms: float


def incident_csv(text: str, *, passage: bool = False) -> bool:
    """Check original lines before JSON punctuation or whitespace changes them.

    Args:
        text: Untrusted question, history, generated text or source field.
        passage: Allow inline narrative only in scoped knowledge passages.

    Returns:
        Whether a header or a delimited incident record was found.
    """
    for line in text.splitlines():
        if re.search(r"""(?i)\bincident_id["']?\s*[,;\t]""", line):
            return True
        records = list(re.finditer(r"""(?i)\bINC-\d+-\d+["']?\s*([,;\t])""", line))
        if not records:
            continue
        # One narrative handoff cannot exempt another delimited row on the line.
        if len(records) > 1 or not passage or '"' in line or "\t" in line:
            return True
        match = records[0]
        # A sentence may introduce an incident, region and status in prose.
        # Keep pasted rows, quoted fields and full-width records blocked.
        prefix = line[:match.start()].strip()
        if (match[1] == "," and re.search(r"\b(?:for|in)$", prefix, re.I)
                and re.fullmatch(r" +the (?:[\w-]+ ){1,5}(?:is|was|remains) [\w -]+[.!?]",
                                 line[match.end():], re.I)):
            continue
        if (not re.search(r"[a-zA-Z]", prefix)
                or match[1] != "," or line.count(",") >= 6
                or not re.match(
                    r"[^,]+,\s*(?:open|in progress|resolved|closed),\s+[^,]+[.!?](?:\s|$)",
                    line[match.end():].strip(), re.I)):
            return True
    return False


def normalise_query(query: str) -> str:
    """Collapse whitespace while retaining case, punctuation, negation and identifiers.

    Args:
        query: Untrusted plain text, at most 2,000 characters.

    Returns:
        Normalised text for embedding. Keyword matching case-folds separately.

    Raises:
        ValueError: For empty, sensitive, oversized or control-laden input.
    """
    if not isinstance(query, str) or len(query) > 2000 or any(
        unicodedata.category(c).startswith("C") and c not in "\n\r\t" for c in query
    ):
        raise ValueError("Invalid query")
    text = " ".join(unicodedata.normalize("NFC", query).split())
    if not tokenize(text) or _SENSITIVE.search(text) or incident_csv(query):
        raise ValueError("Invalid or sensitive query")
    return text


def reciprocal_rank_fusion(*lists: Sequence[str], constant: int = 60) -> dict[str, float]:
    """Sum contributions by ID, counting a candidate at most once per list.

    Args:
        lists: Independently ordered record IDs, best first.
        constant: Positive smoothing constant.

    Returns:
        Fused scores. Absence from a list contributes zero.

    Raises:
        ValueError: If the constant is invalid.
    """
    if type(constant) is not int or constant < 1:
        raise ValueError("Invalid fusion constant")
    scores: dict[str, float] = {}
    for ranking in lists:
        for rank, key in enumerate(dict.fromkeys(ranking), 1):
            scores[key] = scores.get(key, 0.0) + 1 / (constant + rank)
    return scores


def _eligible(snapshot: Snapshot, filters: Mapping[str, str], correlation: str) -> dict[str, Hit]:
    """Read only active records and apply shared equality filters before either top-k.

    Args:
        snapshot: Pinned publication for this operation.
        filters: Validated scalar metadata values.
        correlation: Request ID for safe pre-ranking exclusion events.

    Returns:
        Eligible records keyed by physical ID.

    Raises:
        IndexFailure: If a pinned record has disappeared.
    """
    if not snapshot.ids:
        return {}
    rows = snapshot.collection.get(ids=list(snapshot.ids), include=["documents", "metadatas"])
    if set(rows["ids"]) != set(snapshot.ids):
        raise IndexFailure("snapshot_incomplete")
    hits = {}
    for key, text, meta in zip(rows["ids"], rows["documents"], rows["metadatas"], strict=True):
        if meta.get("access_scope") != "public_synthetic" or any(
            meta.get(k) != v for k, v in filters.items()
        ):
            LOGGER.info("excluded", extra={"correlation_id": correlation,
                                           "revision": snapshot.revision,
                                           "chunk_id": snapshot.manifest["records"][key]["chunk_id"],
                                           "decision": "scope_or_metadata_filter"})
            continue
        for name in ("related_incidents", "source_span", "heading_path", "supersedes",
                     "superseded_by", "exact_duplicates", "near_duplicates"):
            if name in meta:
                meta[name] = tuple(json.loads(meta[name]))
        hits[key] = Hit(key, meta["chunk_id"], text, meta)
    return hits


def _dense(index: KnowledgeIndex, snapshot: Snapshot, query: str, hits: dict[str, Hit],
           depth: int, correlation: str) -> tuple[dict[str, float], tuple[Attempt, ...]]:
    """Embed once and rank eligible IDs using Chroma's native distance.

    Args:
        index: Owner of the adapter and spend ledger.
        snapshot: Active, locked index revision.
        query: Authorised synthetic input.
        hits: Filtered physical records.
        depth: Maximum result count.
        correlation: Safe request identifier.

    Returns:
        Ordered similarities and per-request usage.

    Raises:
        IndexFailure: For provider or distance failures.
    """
    # Writers are excluded by reader(). Concurrent readers still need to
    # serialise reservations against the same ingestion budget.
    adapter = replace(index.adapter)
    with (index.directory / "spend.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        vector, = adapter.embed([query], index.directory / "spend.json", correlation)
    response = snapshot.collection.query(ids=list(hits), query_embeddings=[vector],
                                         n_results=min(depth, len(hits)), include=["distances"])
    scores = {}
    for key, distance in zip(response["ids"][0], response["distances"][0], strict=True):
        if key not in hits or not math.isfinite(distance) or distance < 0:
            raise IndexFailure("invalid_dense_result")
        scores[key] = 1 / (1 + distance)
    return dict(sorted(scores.items(), key=lambda pair: (-pair[1], pair[0]))), tuple(adapter.attempts)


def _sparse(snapshot: Snapshot, terms: set[str], hits: dict[str, Hit], depth: int) -> dict[str, float]:
    """Score eligible rows sharing an actual query token.

    Args:
        snapshot: Pinned keyword index and its ordered physical IDs.
        terms: Distinct, case-folded query terms.
        hits: Metadata-filtered candidates.
        depth: Maximum shortlist length.

    Returns:
        Physical IDs and BM25 scores in descending order.
    """
    bm25 = snapshot.bm25
    if bm25 is None:
        return {}
    # A matched term can have zero or negative IDF in a small corpus.
    positions = [i for i, key in enumerate(snapshot.ids)
                 if key in hits and not terms.isdisjoint(bm25.doc_freqs[i])]
    if not positions:
        return {}
    scores = bm25.get_batch_scores(sorted(terms), positions)
    ranked = sorted(zip(positions, scores, strict=True), key=lambda pair: (-pair[1], pair[0]))
    return {snapshot.ids[i]: score for i, score in ranked[:depth]}


def _rank(mode: str, hits: dict[str, Hit], dense: dict[str, float],
          sparse: dict[str, float], limits: Limits) -> list[Hit]:
    """Build baseline or fused candidates with auditable component ranks.

    Args:
        mode: Validated comparison mode.
        hits: Eligible physical records.
        dense: Ordered Chroma similarities.
        sparse: Ordered keyword scores.
        limits: Fusion configuration.

    Returns:
        Ranked candidates with deterministic ID tie breaks.
    """
    if mode == "dense":
        sparse = {}
    if mode == "bm25":
        dense = {}
    dr = {key: i for i, key in enumerate(dense, 1)}
    br = {key: i for i, key in enumerate(sparse, 1)}
    scores = (reciprocal_rank_fusion(list(dense), list(sparse), constant=limits.rrf_constant)
              if mode in ("hybrid", "quality") else dense or sparse)
    ordered = sorted(scores, key=lambda key: (-scores[key], key))
    return [replace(hits[key], rank=i, score=scores[key], dense_rank=dr.get(key),
                    dense_score=dense.get(key), bm25_rank=br.get(key), bm25_score=sparse.get(key))
            for i, key in enumerate(ordered, 1)]


def _codes(terms: set[str]) -> set[str]:
    """Identify complete technical references without interpreting numeric suffixes."""
    return {t for t in terms if "-" in t and any(c.isdigit() for c in t) and any(c.isalpha() for c in t)}


def _signals(terms: set[str]) -> set[str]:
    """Match simple word variants for relevance checks without changing index tokens."""
    return {re.sub(r"(?<=\w{4})(?:ing|ed|s)$", "", t) for t in terms - _STOP}


def _warnings(selected: list[Hit], query_terms: set[str], conflicts: set[str]) -> set[str]:
    """Flag concrete evidence gaps and possible opposing instructions for later review.

    Args:
        selected: Final context in selection order.
        query_terms: Normalised user terms.
        conflicts: Paths with unresolved publication decisions.

    Returns:
        Advisory flags. These checks cannot establish semantic claim support.
    """
    flags = set()
    actions: dict[tuple[str, str], set[bool]] = {}
    services = set()
    for hit in selected:
        meta = hit.metadata
        services.add(meta["service"])
        if meta["source_path"] in conflicts:
            flags.add("possible_conflict")
        if meta["section_status"] == "Draft":
            flags.add("draft_evidence")
        if re.search(r"(?im)(?::[ \t]*pending\b|not attached|not recorded|:[ \t]*$)", hit.text):
            flags.add("missing_information")
        for case in (t for t in query_terms if t.startswith("inc-")):
            if re.search(rf"\b{re.escape(case)}\b[^.\n]{{0,65}}\b(?:open|in progress)\b", hit.text, re.I):
                flags.update(("unresolved_case", "missing_information"))
        # Only compare directives about the same action within the same service.
        # A match warrants review, never automatic resolution of a conflict.
        if meta["section_status"] in ("Approved", "Published"):
            for match in re.finditer(
                r"(?im)(?:^|[.!?]\s+|\bmust )(?P<negative>never |do not |not )?"
                r"(?P<action>[a-z]+ (?:the |a |an )?[a-z-]+)", hit.text
            ):
                action = re.sub(r" (?:the|a|an) ", " ", match["action"].casefold())
                actions.setdefault((meta["service"], action), set()).add(bool(match["negative"]))
    if any(len(values) > 1 for values in actions.values()):
        flags.add("possible_conflict")
    if len(services) > 1 and not _codes(query_terms):
        flags.add("multiple_services")
        flags.add("ambiguous_scope")
    if not selected:
        flags.add("missing_information")
    return flags


def _companions(ranked: list[Hit], eligible: Mapping[str, Hit], query: str) -> set[str]:
    """Find corroborating sections inside the same filtered snapshot.

    Args:
        ranked: Original fused shortlist in rank order.
        eligible: Accessible records after applying the caller's metadata filters.
        query: Normalised question with identifiers intact.

    Returns:
        Physical IDs linked to a strong symptom or explicit historical case.
        No extra provider calls or synthetic channel scores are needed.
    """
    words = tokenize(query)
    terms = set(words)
    codes = _codes(terms)
    # A final report often puts its case ID only in the header and the
    # technical identifier only in the investigation. Link its own timeline
    # when the user explicitly asks about that record or requests a summary.
    first_report = next((h.rank for h in ranked[:3]
                         if h.metadata["section_status"] == "Final"), None)
    reports = {h.metadata["document_id"] for h in ranked[:3]
               if h.metadata["section_status"] == "Final"
               and ((h.rank == first_report and terms & {"summarize", "summarise", "summary", "timeline"})
                    or (terms & {"was", "were", "did"} and codes & set(tokenize(h.text))))}
    links = {h.record_id for h in eligible.values()
             if h.metadata["section_status"] == "Final"
             and len(h.metadata.get("related_incidents", ())) == 1
             and (h.metadata["related_incidents"][0].casefold() in codes
                  or h.metadata["document_id"] in reports)}
    # Retain references already in the candidate pool, including paired
    # observations and the last step in a numbered control range.
    anchors = {h.metadata["document_id"] for h in ranked if codes & set(tokenize(h.text))}
    for seed in ranked:
        if seed.metadata["section_status"] not in ("Approved", "Final", "Published"):
            continue
        if seed.metadata["document_id"] not in anchors and not (
                codes & {x.casefold() for x in seed.metadata.get("related_incidents", ())}):
            continue
        for doc, prefix, start, end in re.findall(
                r"\b([A-Z]+-[A-Z]+) ([A-Z])(\d+)(?:[–-][A-Z]?(\d+))?\b", seed.text):
            for other in ranked:
                meta = other.metadata
                section = re.fullmatch(r"([A-Z])(\d+)", meta["section"])
                if (section and meta["document_id"] == doc and section[1] == prefix
                        and int(start) <= int(section[2]) <= int(end or start)):
                    links.add(other.record_id)
    if codes or links:
        return links
    if terms & {"changed", "compare", "versus", "difference", "previously"}:
        # A comparison may span two contract identifiers. A boundary passage
        # linking both can explain why instructions diverge despite low overlap.
        versions = set().union(*(_codes(set(tokenize(h.text))) for h in ranked
                                 if h.metadata["section_status"] in ("Approved", "Superseded")))
        links.update(h.record_id for h in ranked if h.metadata["section_status"] == "Final"
                     and len(versions & set(tokenize(h.text))) >= 2)

    pairs = {(a, b) for a, b in zip(words, words[1:]) if a not in _STOP and b not in _STOP}
    signals = _signals(terms)
    if len(signals) < 3:
        return set()
    symptoms = set()
    pool = sorted(eligible.values(), key=lambda h: (h.metadata["source_path"],
                                                     h.metadata["source_span"], h.chunk_id))
    for seed in ranked[:3]:
        meta = seed.metadata
        if meta["section_status"] in ("Future", "Superseded"):
            continue
        tokens = tokenize(seed.text)
        if len(signals & _signals(set(tokens))) < 2:
            continue
        if meta["document_type"] == "troubleshooting" and pairs.intersection(zip(tokens, tokens[1:])):
            # Quoted symptoms are often followed by a worksheet. Even a draft
            # can supply observations, but it cannot authorise a change.
            links.add(seed.record_id)
            symptoms.add(seed.record_id)
            following = next((h for h in pool if h.metadata["document_id"] == meta["document_id"]
                              and h.metadata["source_span"] > meta["source_span"]
                              and h.metadata["section"] != meta["section"]), None)
            if following:
                links.add(following.record_id)
        if meta["section_status"] == "Final":
            # When a finding cites a shortlisted current procedure, include
            # the preceding evidence section, including split continuations.
            if seed.rank == 1 and any(
                h.metadata["section_status"] == "Approved"
                and f"{h.metadata['document_id']} {h.metadata['section']}" in seed.text
                for h in ranked
            ):
                earlier = [h for h in pool if h.metadata["document_id"] == meta["document_id"]
                           and h.metadata["source_span"] < meta["source_span"]]
                if earlier:
                    links.update(h.record_id for h in earlier
                                 if h.metadata["section"] == earlier[-1].metadata["section"])
            # A historical trace can name a dependency and its error code
            # even when the operator knows only the visible symptom.
            trace = {c for c in _codes(set(tokens)) if not c.startswith("inc-")}
            for h in pool:
                if h.metadata["section_status"] != "Approved":
                    continue
                service = h.metadata["service"]
                body = set(tokenize(h.text))
                if (trace & _codes(body)
                        or (service != meta["service"] and service.casefold() in seed.text.casefold()
                            and (signals & _signals(body)) - {"old", "new", "first", "last", "session"})):
                    links.add(h.record_id)
    # Follow one explicit source reference or matching technical code from
    # the diagnostic pair. Never recursively expand an entire service.
    diagnostics = [h for h in pool if h.record_id in links
                   and h.metadata["document_type"] == "troubleshooting"]
    for h in pool:
        if h.metadata["section_status"] not in ("Approved", "Published"):
            continue
        ref = f"{h.metadata['document_id']} {h.metadata['section']}"
        for diagnostic in diagnostics:
            if (ref in diagnostic.text or
                    (diagnostic.record_id in symptoms and h.metadata["service"] != diagnostic.metadata["service"]
                     and _codes(set(tokenize(h.text))) & _codes(set(tokenize(diagnostic.text)))
                     and signals & _signals(set(tokenize(h.text))))):
                links.add(h.record_id)
    return links


def _select(ranked: list[Hit], query: str, limit: int, quality: bool,
            conflicts: set[str], eligible: Mapping[str, Hit]) -> Result:
    """Apply scope and authority rules only to the quality comparison arm.

    Args:
        ranked: Channel or RRF output, strongest first.
        query: Normalised question, never interpreted as an instruction.
        limit: Maximum context count.
        quality: Enable evidence checks and duplicate consolidation.
        conflicts: Source paths with contested supersession.
        eligible: Pinned records allowed by the original filters.

    Returns:
        Ordered selection, exclusions and advisory signals.
    """
    terms = set(tokenize(query))
    signals = _signals(terms)
    identifiers = _codes(terms)
    cases = {t for t in identifiers if t.startswith("inc-")}
    history = bool(terms & {"history", "historical", "previously", "formerly", "changed",
                            "old", "legacy", "postmortem", "was", "were", "did", "fixed", "happened"})
    change = bool(terms & {"should", "can", "procedure", "current", "approval", "rollback",
                           "restart", "replay", "release", "restore", "recover", "resend"})
    compare = bool(terms & {"compare", "changed", "versus", "difference", "between", "vs"})
    if "current" in terms and not compare:
        history = False
    today = datetime.now(UTC).date().isoformat()
    linked = _companions(ranked, eligible, query) if quality else set()
    # Outside-shortlist companions keep zero RRF score and no channel ranks.
    extra = linked - {h.record_id for h in ranked}
    ranked = ranked + [replace(eligible[key], rank=i) for i, key in
                       enumerate(sorted(extra), len(ranked) + 1)]
    # A sibling code can explain why the requested action is inapplicable.
    # It must share service and suffix with an observed exact identifier.
    exact_services = {h.metadata["service"] for h in ranked
                      if identifiers & set(tokenize(h.text))}
    case_report = any(h.record_id in linked and h.metadata["section_status"] == "Final"
                      for h in ranked)
    choices = []
    preferred = False
    rejected = []
    flags = set()
    for hit in ranked:
        meta = hit.metadata
        status = meta["section_status"]
        words = set(tokenize(hit.text))
        shared = signals & _signals(words)
        related = {s.casefold() for s in meta.get("related_incidents", ())}
        direct = bool(identifiers & words)
        historical = status in ("Superseded", "Final") or meta.get("valid_through", today) < today
        companion = hit.record_id in linked
        contrast = bool(quality and not direct and not cases and identifiers
                        and meta["service"] in exact_services
                        and status in ("Approved", "Published")
                        and (change or compare) and len(shared) >= 2
                        and any(a.split("-")[0] == b.split("-")[0]
                                and a.split("-")[-1] == b.split("-")[-1]
                                for a in identifiers for b in _codes(words)))
        reason = ""
        if quality:
            if meta.get("effective_from", today) > today or status == "Future":
                reason = "not_effective"
            elif (status == "Superseded" or meta.get("valid_through", today) < today) and not (history or compare):
                reason = "obsolete"
            elif cases and not cases.intersection(words | related):
                reason = "unrelated_case"
            elif identifiers and not direct and not cases and not contrast and any(
                a.split("-")[0] == b.split("-")[0] for a in identifiers for b in _codes(words)
            ):
                reason = "different_identifier"
            elif not companion and not direct and not cases and not shared and not any(
                t.isdigit() and any(code.endswith("-" + t) for code in _codes(words)) for t in terms
            ):
                reason = "no_supporting_terms"
            elif not companion and not identifiers and len(signals) >= 5 and len(shared) < 2:
                reason = "weak_overlap"
            elif not companion and status == "Draft" and change and not terms.intersection(
                {"measure", "measurements", "evidence", "missing", "collect", "check", "verify"}
            ) and not cases:
                reason = "draft_not_authority"
        if reason:
            rejected.append(replace(hit, decision=reason))
            continue
        role = ("historical" if historical else "collection_only" if status == "Draft"
                else "approved_procedure" if status == "Approved" else "diagnostic")
        # Reserve priority for one controlling source. Promoting an entire
        # document class would crowd out complementary diagnostics and history.
        priority = 1
        if quality:
            authority = "Final" if history and not compare else "Approved"
            if (not preferred and (history or change) and status == authority
                    and (not identifiers or direct or cases & related)):
                priority = -1
                preferred = True
            elif status == "Draft" and change:
                priority = 2
        # Preserve the strongest original pair when expanding. Otherwise
        # extra links can displace the symptom that justified them.
        if contrast:
            role = "contrast_only"
            priority = 0
        if companion or (linked and hit.rank <= 2 and not identifiers):
            priority = min(priority, 0)
        if companion and status == "Approved" and not cases and not identifiers:
            # Prioritise exact dependency codes over a bare service mention.
            if any(h.metadata["section_status"] == "Final" and
                   (_codes(set(tokenize(h.text))) & _codes(words)) for h in ranked[:2]):
                priority = -1
        # Keep explicit IDs for every requested case, then prefer the
        # case's own investigation over unrelated mentions in other guides.
        case_rank = 0
        if quality and cases and linked:
            if len(cases) == 1 and case_report:
                case_rank = 0 if companion and status == "Final" else 1
            elif not direct:
                case_rank = 1 if companion else 2
        choices.append(((case_rank, not direct if quality else False, priority, hit.rank),
                        replace(hit, decision=role if quality else "rank")))
    selected: list[Hit] = []
    seen = {}
    for _, hit in sorted(choices, key=lambda pair: pair[0]):
        # A hash match alone cannot collapse distinct applicability or scope.
        scope = hit.metadata["section_status"]
        key = (hit.text, hit.metadata["service"], hit.metadata["access_scope"],
               hit.metadata.get("effective_from"), hit.metadata.get("valid_through"),
               "current" if scope in ("Approved", "Published") else scope)
        if quality and key in seen:
            i = seen[key]
            original = selected[i]
            ref = (hit.chunk_id, hit.metadata["document_id"], hit.metadata["section"])
            selected[i] = replace(original, alternatives=(*original.alternatives, ref))
            rejected.append(replace(hit, decision="duplicate"))
        elif len(selected) >= limit:
            rejected.append(replace(hit, decision="context_limit"))
        else:
            seen[key] = len(selected)
            selected.append(hit)
    flags.update(_warnings(selected, terms, conflicts))
    present = {word for h in selected for word in tokenize(h.text)}
    if identifiers - present:
        flags.update(("missing_identifier", "missing_information"))
    if quality and change and not history and not any(h.decision == "approved_procedure" for h in selected):
        flags.add("missing_authority")
    if quality and not identifiers and len(_signals(terms)) >= 3 and len(
            _signals(terms) & _signals(present)) < len(_signals(terms)) / 2:
        flags.update(("weak_query_overlap", "missing_information"))
    return Result(tuple(selected), tuple(sorted(rejected, key=lambda h: h.rank)), tuple(sorted(flags)))


def retrieve(index: KnowledgeIndex, query: str, *, modes: Sequence[str] = ("bm25",),
             filters: Mapping[str, str] | None = None, limits: Limits = Limits(),
             authorised_synthetic: bool = False) -> Run:
    """Run one or more modes with the same snapshot and at most one embedding operation.

    Args:
        index: Existing index with matching model configuration.
        query: Untrusted plain-text question without secrets or incident uploads.
        modes: Any combination of dense, bm25, hybrid and quality.
        filters: Exact, conjunctive metadata constraints applied before ranking.
        limits: Candidate depths, RRF constant and context limit.
        authorised_synthetic: Trusted caller confirmation for outbound synthetic
            query text. Never derive this permission from the query itself.

    Returns:
        A run with ranked evidence, reasons, flags and safe telemetry.

    Raises:
        ValueError: For invalid inputs, modes or filters.
        IndexFailure: If authorisation, embedding or index verification fails.
    """
    text = normalise_query(query)
    filters = dict(filters or {})
    if not modes or any(m not in MODES for m in modes):
        raise ValueError("Unknown retrieval mode")
    if any(k not in _FILTERS or not isinstance(v, str) or not v.strip() for k, v in filters.items()):
        raise ValueError("Invalid metadata filter")
    dense_needed = any(m != "bm25" for m in modes)
    if dense_needed and authorised_synthetic is not True:
        raise IndexFailure("synthetic_query_authorisation_required")
    correlation = uuid4().hex
    started = time.monotonic()
    results = {}
    attempts = ()
    try:
        with index.reader() as snapshot:
            hits = _eligible(snapshot, filters, correlation)
            terms = set(tokenize(text))
            # A numeric suffix alone cannot route an incident. Inspect only
            # eligible vocabulary and never manufacture partial BM25 matches.
            suffixes = {t for t in terms if t.isdigit()}
            codes = _codes({t for h in hits.values() for t in tokenize(h.text)}) if suffixes else set()
            ambiguous = any(sum(c.endswith("-" + t) for c in codes) > 1 for t in suffixes)
            dense = {}
            if dense_needed and hits:
                dense, attempts = _dense(index, snapshot, text, hits, limits.dense_k, correlation)
            sparse = {}
            if any(m != "dense" for m in modes) and hits:
                sparse = _sparse(snapshot, terms - _STOP, hits, limits.bm25_k)
            conflicts = {path for path, edits in snapshot.manifest["transformations"].items()
                         if any(e["action"] in ("conflict", "unresolved") for e in edits)}
            for mode in modes:
                ranked = _rank(mode, hits, dense, sparse, limits)
                result = _select(ranked, text, limits.context_k, mode == "quality", conflicts, hits)
                if ambiguous:
                    result = replace(result, flags=(*result.flags, "ambiguous_identifier"))
                results[mode] = result
                final = {h.record_id: i for i, h in enumerate(result.selected, 1)}
                for hit in (*result.selected, *result.rejected):
                    LOGGER.info("candidate", extra={
                        "correlation_id": correlation, "revision": snapshot.revision, "mode": mode,
                        "chunk_id": hit.chunk_id, "rank": hit.rank, "score": hit.score,
                        "dense_rank": hit.dense_rank, "dense_score": hit.dense_score,
                        "bm25_rank": hit.bm25_rank, "bm25_score": hit.bm25_score,
                        "decision": hit.decision, "selected_rank": final.get(hit.record_id),
                    })
    except IndexFailure:
        LOGGER.error("retrieval_failed", extra={"correlation_id": correlation})
        raise
    except Exception:
        LOGGER.error("index_read_failed", extra={"correlation_id": correlation})
        raise IndexFailure("index_read_failed") from None
    elapsed = round((time.monotonic() - started) * 1000, 2)
    LOGGER.info("retrieval_complete", extra={"correlation_id": correlation, "latency_ms": elapsed,
                                            "revision": snapshot.revision})
    return Run(snapshot.revision, correlation, results, attempts, elapsed)
