"""Exercise baseline, fusion and R1–R9 evidence selection with offline vectors."""

import hashlib
import json
import logging
from pathlib import Path

import httpx
import pytest

from src.document_loader import LocalMarkdownConnector
from src.embeddings import DIMENSIONS, IndexFailure, OpenRouter
from src.knowledge_index import KnowledgeIndex, tokenize
from src.retrieval import MODES, Limits, Result, normalise_query, reciprocal_rank_fusion, retrieve


def _mock(request: httpx.Request) -> httpx.Response:
    """Return deterministic unit vectors from token counts without external traffic."""
    payload = json.loads(request.content)
    rows = []
    for i, text in enumerate(payload["input"]):
        values = [0.0] * DIMENSIONS
        for token in tokenize(text):
            slot = int(hashlib.sha256(token.encode()).hexdigest(), 16) % DIMENSIONS
            values[slot] += 1
        norm = sum(v * v for v in values) ** 0.5
        rows.append({"index": i, "embedding": [v / norm for v in values]})
    return httpx.Response(200, json={"model": payload["model"], "data": rows,
                                    "usage": {"total_tokens": 3, "cost": 0.000001}})


@pytest.fixture(scope="module")
def corpus(tmp_path_factory: pytest.TempPathFactory) -> KnowledgeIndex:
    """Build an isolated synthetic corpus without reading reviewer answers."""
    provider = OpenRouter("openai/text-embedding-3-small", "fake", transport=httpx.MockTransport(_mock))
    db = KnowledgeIndex(provider, tmp_path_factory.mktemp("evidence"))
    db.refresh()
    return db


def _refs(result: Result) -> list[str]:
    """Return safe citation labels in context order."""
    return [f"{h.metadata['document_id']}#{h.metadata['section']}" for h in result.selected]


def _quality(db: KnowledgeIndex, query: str) -> Result:
    """Run the quality arm against the offline adapter."""
    return retrieve(db, query, modes=("quality",), authorised_synthetic=True).results["quality"]


@pytest.mark.parametrize("query", ["  ", "?", "x" * 2001, "before\x00after", "token=private",
                                   "incident_id,title,description", "user@example.org"])
def test_rejected_input(query: str) -> None:
    """Invalid and sensitive text fails before opening the provider."""
    with pytest.raises(ValueError):
        normalise_query(query)


def test_identifiers(corpus: KnowledgeIndex, monkeypatch: pytest.MonkeyPatch) -> None:
    """R3 preserves complete codes and intent, with no paid calls or nonmatches."""
    def blocked(*args: object, **kwargs: object) -> None:
        """Fail if lexical retrieval tries to embed text."""
        pytest.fail("unexpected embedding")

    monkeypatch.setattr(OpenRouter, "embed", blocked)
    assert normalise_query("  Do NOT\n replay  QD-IDX-429. ") == "Do NOT replay QD-IDX-429."
    assert _refs(retrieve(corpus, "qd-idx-429").results["bm25"]) == ["TG-QD#Q3"]
    assert _refs(retrieve(corpus, "QD-MSG-429").results["bm25"]) == ["RB-QD#Q3"]
    empty = retrieve(corpus, "QD-IDX-4290").results["bm25"]
    assert not empty.selected and "missing_information" in empty.flags
    with pytest.raises(IndexFailure, match="authorisation"):
        retrieve(corpus, "example", modes=("dense",))
    with pytest.raises(ValueError):
        retrieve(corpus, "example", filters={"$or": "invalid"})
    with pytest.raises(ValueError):
        Limits(dense_k=0)


def test_fusion_math() -> None:
    """One-based ranks favour shared evidence and never double count a list."""
    scores = reciprocal_rank_fusion(["a", "b", "a"], ["b", "c"], constant=10)
    assert scores == {"a": 1/11, "b": 1/12 + 1/11, "c": 1/12}


def test_modes_and_tracing(corpus: KnowledgeIndex, caplog: pytest.LogCaptureFixture) -> None:
    """Check exact self-similarity, channel ranks, shared billing and safe logs."""
    question = retrieve(corpus, "QD-IDX-429").results["bm25"].selected[0].text
    with caplog.at_level(logging.INFO, logger="src.retrieval"):
        run = retrieve(corpus, question, modes=MODES, limits=Limits(context_k=2),
                       authorised_synthetic=True)
    assert len(run.attempts) == 1 and run.attempts[0].tokens == 3
    assert run.results["dense"].selected[0].score == pytest.approx(1)
    assert _refs(run.results["dense"])[0] == "TG-QD#Q3"
    for mode, result in run.results.items():
        assert len(result.selected) <= 2
        if mode in ("hybrid", "quality"):
            for hit in result.selected:
                assert hit.score == pytest.approx(sum(1/(60+r) for r in
                                                       (hit.dense_rank, hit.bm25_rank) if r))
    events = [r for r in caplog.records if r.msg == "candidate"]
    assert events and all(r.correlation_id == run.correlation_id for r in events)
    assert any(r.decision == "context_limit" and r.selected_rank is None for r in events)
    assert all("QD-IDX-429" not in str(vars(r)) for r in events)


def test_filter_before_top_k(corpus: KnowledgeIndex) -> None:
    """Both channels search the eligible pool before truncation, even at depth one."""
    limits = Limits(dense_k=1, bm25_k=1)
    results = retrieve(corpus, "portal lookup callback", modes=MODES, limits=limits,
                       filters={"document_id": "RB-LG", "section": "A2"},
                       authorised_synthetic=True).results
    assert all(_refs(result) == ["RB-LG#A2"] for result in results.values())
    empty = retrieve(corpus, "example", modes=MODES, filters={"service": "Absent"},
                     authorised_synthetic=True)
    assert not empty.attempts and all(not r.selected for r in empty.results.values())


def test_duplicates_and_current(corpus: KnowledgeIndex) -> None:
    """R9 consolidate exact copies, preserve historical differences and reject stale controls."""
    result = _quality(corpus, "relay acknowledged alert event acknowledgement Messaging Support")
    equivalent = [h for h in result.selected if h.alternatives]
    assert len(equivalent) == 1
    assert {equivalent[0].metadata["document_id"], equivalent[0].alternatives[0][1]} == {"RB-QD", "TG-QD"}
    assert any(h.decision == "duplicate" for h in result.rejected)
    current = _quality(corpus, "Should we restart digest alerts at full rate?")
    assert "RB-QD#Q4" in _refs(current) and "TG-QD#Q4" not in _refs(current)
    assert any(h.decision == "obsolete" for h in current.rejected)
    compare = _quality(corpus, "Compare old and current contract export currencyCode mapping")
    assert {"TG-RL#L2", "RB-RL#L2"} <= set(_refs(compare))


@pytest.mark.parametrize(("query", "required"), [
    ("sign-in loop callback signature cookie", {"TG-LG#B1", "TG-LG#B2"}),
    ("uploads fail readable remote staging disconnect", {"TG-DR#D1", "RB-EV#E1"}),
    ("backup snapshot lease release approval writer readings", {"TG-EV#E3", "RB-EV#E3"}),
    ("DR-PATH-413 measure negotiated sizes drops rollback", {"TG-DR#D2", "RB-DR#D3"}),
    ("portal callback lookup resolver", {"RB-DR#D2", "RB-LG#A2"}),
    ("posting renewal timeout", {"TG-LG#B3", "RB-RL#L5"}),
])
def test_complements(corpus: KnowledgeIndex, query: str, required: set[str]) -> None:
    """R1, R2, R4–R7 retain distinct diagnostic branches and complementary controls."""
    result = _quality(corpus, query)
    assert required <= set(_refs(result)), _refs(result)


def test_gaps_and_history(corpus: KnowledgeIndex) -> None:
    """R8–R9 separate pending cases from resolved precedents and missing facts."""
    current = _quality(corpus, "What fixed INC-2026-0197?")
    assert "unresolved_case" in current.flags and "missing_information" in current.flags
    assert all(h.metadata["document_id"] != "PM-LG" for h in current.selected)
    solved = _quality(corpus, "What happened to INC-2026-0007?")
    assert _refs(solved)[0].startswith("PM-LG")
    assert "missing_information" in _quality(corpus, "contractual SLA penalty").flags
    assert "missing_information" in _quality(corpus, "INC-2026-0196 missing ceiling counter").flags


def test_failure(corpus: KnowledgeIndex, monkeypatch: pytest.MonkeyPatch) -> None:
    """Provider failures cannot silently become successful hybrid runs."""
    failing = httpx.MockTransport(lambda request: httpx.Response(401, text="private"))
    monkeypatch.setattr(corpus.adapter, "transport", failing)
    with pytest.raises(IndexFailure, match="http_401"):
        _quality(corpus, "test")
    assert retrieve(corpus, "QD-IDX-429").results["bm25"].selected


def test_revisions_and_conflict(tmp_path: Path) -> None:
    """A second writer invalidates both channels together and opposing directives are flagged."""
    for folder in ("runbooks", "postmortems", "troubleshooting"):
        (tmp_path / folder).mkdir()
    connector = LocalMarkdownConnector(tmp_path)
    from tests.test_knowledge_index import source

    source(tmp_path / "runbooks/a.md", "RB-AA", "Restart the queue. ABC-123.")
    adapter = OpenRouter("openai/text-embedding-3-small", "fake", transport=httpx.MockTransport(_mock))
    index = KnowledgeIndex(adapter, tmp_path / "db")
    initial = index.refresh(connector)
    assert retrieve(index, "ABC-123").revision == initial["revision"]
    source(tmp_path / "runbooks/b.md", "RB-BB", "Never restart the queue. DEF-123.")
    published = KnowledgeIndex(adapter, index.directory).refresh(connector)
    run = retrieve(index, "restart queue", modes=MODES, authorised_synthetic=True)
    assert run.revision == published["revision"] != initial["revision"]
    assert all(len(r.selected) == 2 for r in run.results.values())
    assert "possible_conflict" in run.results["quality"].flags


def test_numeric_ambiguity(corpus: KnowledgeIndex) -> None:
    """R7 flag suffix ambiguity even when no complete token matches BM25."""
    result = retrieve(corpus, "408").results["bm25"]
    assert "ambiguous_identifier" in result.flags and not result.selected


def test_baseline_isolation_and_budget(corpus: KnowledgeIndex) -> None:
    """Comparing modes does not charge three times or change lexical results."""
    ledger = corpus.directory / "spend.json"
    before = float(ledger.read_text())
    query = "restart digest alerts relay acceptance"
    lexical = retrieve(corpus, query).results["bm25"]
    assert float(ledger.read_text()) == before
    comparison = retrieve(corpus, query, modes=MODES, authorised_synthetic=True)
    assert float(ledger.read_text()) == pytest.approx(before + 0.000001, abs=1e-12)
    assert comparison.results["bm25"] == lexical
    assert all(h.dense_rank is None for h in lexical.selected)
    assert all(h.bm25_rank is None for h in comparison.results["dense"].selected)


def test_authority_keeps_supporting_evidence(corpus: KnowledgeIndex) -> None:
    """An approved but weak match cannot displace a relevant recovery record."""
    result = _quality(corpus, "Should we restart digest alerts at full rate after the first relay acceptance?")
    assert _refs(result)[0] == "RB-QD#Q4"
    assert "PM-QD#Q2" in _refs(result)
    assert all(h.metadata["service"] == "Quill Desk" for h in result.selected)
    assert "ambiguous_scope" not in result.flags
    assert any(h.decision == "weak_overlap" for h in result.rejected)


@pytest.mark.parametrize(("query", "groups"), [
    ("After I sign in and land back on the login page, can I refresh keys?",
     {"TG-LG#B1", "TG-LG#B2", "RB-LG#A2"}),
    ("Uploads fail but reads work. Is staging safe to purge?",
     {"TG-DR#D1", "TG-DR#D2", "TG-EV#E2", "RB-EV#E2"}),
    ("The portal will not load. Old sessions work, no new callback arrives. What should I check?",
     {"PM-DR#D2", "RB-DR#D2", "RB-LG#A2"}),
    ("Summarize the West alert recovery and backlog", {"PM-QD#Q1", "PM-QD#Q2", "PM-QD#Q3"}),
    ("Which run held EV-LS-803 and how was it restored?",
     {"PM-EV#E1", "PM-EV#E2", "PM-EV#E3", "PM-EV#E4"}),
    ("Compare INC-2026-0019 with INC-2026-0200. Was it fixed?",
     {"PM-RL#L2", "PM-RL#L3", "RB-RL#L1", "RB-RL#L4"}),
])
def test_symptom_evidence(corpus: KnowledgeIndex, query: str, groups: set[str]) -> None:
    """Recover complementary groups without supplying diagnostic jargon in the input."""
    result = _quality(corpus, query)
    assert groups <= set(_refs(result))
    assert len(result.selected) <= 5
    for hit in result.selected:
        if hit.metadata["section_status"] == "Draft":
            assert hit.decision == "collection_only"
        if hit.dense_rank is None and hit.bm25_rank is None:
            assert hit.score == 0


def test_companions_obey_filters(corpus: KnowledgeIndex) -> None:
    """A companion lookup cannot reintroduce records excluded before ranking."""
    run = retrieve(corpus, "Uploads fail but reads work. Is staging safe to purge?",
                   filters={"document_id": "TG-DR"}, modes=("quality",),
                   authorised_synthetic=True)
    hits = run.results["quality"].selected
    assert hits and all(hit.metadata["document_id"] == "TG-DR" for hit in hits)


@pytest.mark.parametrize("row", ['"INC-2031-0101","a","b","c"', "INC-2031-0101,a,b,c",
                                 '"incident_id","title","description"'])
def test_csv_before_embedding(corpus: KnowledgeIndex, row: str) -> None:
    """Direct dense retrieval also rejects pasted incident data before charging."""
    before = (corpus.directory / "spend.json").read_bytes()
    with pytest.raises(ValueError):
        _quality(corpus, row)
    assert (corpus.directory / "spend.json").read_bytes() == before


def test_same_suffix_contrast(tmp_path: Path) -> None:
    """Keep useful same-service contrasts, favouring the actual identifier."""
    from tests.test_knowledge_index import source

    for name in ("runbooks", "troubleshooting", "postmortems"):
        (tmp_path / name).mkdir()
    source(tmp_path / "runbooks/a.md", "RB-AA", "SR-ONE-451 means upload rejected.")
    source(tmp_path / "runbooks/b.md", "RB-BB", "SR-TWO-451 means payment timeout. Restart payments.")
    adapter = OpenRouter("openai/text-embedding-3-small", "offline", transport=httpx.MockTransport(_mock))
    index = KnowledgeIndex(adapter, tmp_path / "db")
    index.refresh(LocalMarkdownConnector(tmp_path))
    result = _quality(index, "SR-ONE-451 should we restart payments?")
    assert _refs(result) == ["RB-AA#A1", "RB-BB#A1"]
    assert result.selected[1].decision == "contrast_only"
    assert _refs(_quality(index, "SR-ONE-451")) == ["RB-AA#A1"]
