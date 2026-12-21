"""Exercise real temporary Chroma storage with exclusively mocked HTTP traffic."""

import json
import logging
from pathlib import Path

import httpx
import pytest

import src.knowledge_index as index
from src.document_loader import LocalMarkdownConnector
from src.embeddings import DIMENSIONS, MODEL_USD_PER_MILLION, IndexFailure, OpenRouter, validate_vector
from src.knowledge_index import KnowledgeIndex, tokenize


def source(path: Path, identity: str, body: str = "Check NET-408.", owner: str = "Team",
           extra: str = "") -> None:
    """Write one synthetic source with independently variable metadata and text."""
    path.write_text(f"""---
document_id: {identity}
title: Example
source_system: Confluence
service: Sample
owner: {owner}
version: "1.0"
status: Approved
created: "2026-01-01"
last_updated: "2026-01-02"
related_incidents: []
{extra}
---
# Example
## A1 | Verify
{body}
""")


@pytest.fixture
def connector(tmp_path: Path) -> LocalMarkdownConnector:
    """Provide three complete folders with duplicate text under distinct IDs."""
    root = tmp_path / "input"
    for name in ("runbooks", "postmortems", "troubleshooting"):
        (root / name).mkdir(parents=True)
    source(root / "runbooks/a.md", "RB-AA")
    source(root / "runbooks/b.md", "RB-BB")
    return LocalMarkdownConnector(root)


@pytest.fixture
def adapter(monkeypatch: pytest.MonkeyPatch) -> OpenRouter:
    """Return a provider with reversed responses to exercise index mapping."""
    def respond(request: httpx.Request) -> httpx.Response:
        """Encode input length in each vector to expose ordering errors."""
        data = json.loads(request.content)
        rows = [{"index": i, "embedding": [len(text)] + [0.0] * (DIMENSIONS - 1)}
                for i, text in enumerate(data["input"])]
        return httpx.Response(200, json={"model": data["model"].split("/")[-1],
                              "data": rows[::-1], "usage": {"total_tokens": 8, "cost": 0.0001}})

    monkeypatch.setitem(MODEL_USD_PER_MILLION, "demo/model", 4.0)
    monkeypatch.setitem(MODEL_USD_PER_MILLION, "demo/other", 8.0)
    return OpenRouter("demo/model", "SECRET", transport=httpx.MockTransport(respond))


def test_persistence(tmp_path: Path, adapter: OpenRouter, connector: LocalMarkdownConnector) -> None:
    """Reopen on disk, verify duplicate reuse, provenance and unchanged zero spend."""
    store = tmp_path / "store"
    first = KnowledgeIndex(adapter, store).refresh(connector)
    assert first["records"] == 2 and first["new_embeddings"] == first["requests"] == 1
    assert first["tokens"] == 8 and first["cost"] == 0.0001
    restarted = KnowledgeIndex(adapter, store)
    with restarted.reader() as snapshot:
        rows = snapshot.collection.get(include=["embeddings", "metadatas"])
        assert set(snapshot.ids) == set(rows["ids"])
        assert snapshot.bm25.corpus_size == 2 and "net-408" in snapshot.bm25.idf
        assert rows["embeddings"].shape == (2, 1536)
        assert {m["document_id"] for m in rows["metadatas"]} == {"RB-AA", "RB-BB"}
        assert len({m["chunk_id"] for m in rows["metadatas"]}) == 2
    second = restarted.refresh(connector)
    assert second["unchanged"] == 2 and second["revision"] == first["revision"]
    assert not second["published"] and second["requests"] == second["new_embeddings"] == 0
    assert len(adapter.attempts) == 1


def test_refresh(tmp_path: Path, adapter: OpenRouter, connector: LocalMarkdownConnector) -> None:
    """Exercise a cached reader across another writer's changes and deletions."""
    reader = KnowledgeIndex(adapter, tmp_path / "db")
    writer = KnowledgeIndex(adapter, tmp_path / "db")
    reader.refresh(connector)
    folder = connector.root / "runbooks"
    source(folder / "a.md", "RB-AA", owner="Other", extra="supersedes: [RB-BB#A1]")
    update = writer.refresh(connector)
    assert update["changed"] == 1 and update["requests"] == 0
    with reader.reader() as snap:
        assert snap.revision == update["revision"]
        meta = {m["document_id"]: m for m in snap.collection.get()["metadatas"]}
        assert meta["RB-AA"]["owner"] == "Other"
        assert meta["RB-BB"]["section_status"] == "Superseded"
    source(folder / "a.md", "RB-AA", "Test ERR-123.")
    source(folder / "c.md", "RB-CC", "New longer message.")
    result = writer.refresh(connector)
    assert result["added"] == result["changed"] == result["unchanged"] == 1
    assert result["new_embeddings"] == 2
    with reader.reader() as snap:
        assert "err-123" in snap.bm25.idf
        rows = snap.collection.get(include=["documents", "embeddings", "metadatas"])
        for text, vec, meta in zip(rows["documents"], rows["embeddings"], rows["metadatas"]):
            assert vec[0] == len(text) and meta["section_status"] == "Approved"
            assert json.loads(meta["exact_duplicates"]) == []
    (folder / "a.md").unlink()
    result = writer.refresh(connector)
    assert result["deleted"] == 1 and result["new_embeddings"] == 0
    with reader.reader() as snap:
        assert "err-123" not in snap.bm25.idf
        assert set(snap.ids) == set(snap.collection.get()["ids"])
    for path in folder.glob("*.md"):
        path.unlink()
    assert writer.refresh(connector)["deleted"] == 2
    with reader.reader() as snap:
        assert not snap.ids and snap.bm25 is None and snap.collection.count() == 0


def test_failure(tmp_path: Path, adapter: OpenRouter, connector: LocalMarkdownConnector,
                 monkeypatch: pytest.MonkeyPatch) -> None:
    """A partial listing, failed verification or provider outage cannot replace active data."""
    db = KnowledgeIndex(adapter, tmp_path / "db")
    original = db.refresh(connector)
    (connector.root / "postmortems").rmdir()
    with pytest.raises(IndexFailure, match="incomplete"):
        db.refresh(connector)
    (connector.root / "postmortems").mkdir()
    source(connector.root / "runbooks/a.md", "RB-AA", "Different content.")
    with monkeypatch.context() as patch:
        patch.setattr(index, "_keywords", lambda *args: 1 / 0)
        with pytest.raises(IndexFailure, match="staging"):
            db.refresh(connector)
    adapter.transport = httpx.MockTransport(lambda req: httpx.Response(401, text="SECRET"))
    with pytest.raises(IndexFailure, match="http_401"):
        db.refresh(connector)
    with KnowledgeIndex(adapter, db.directory).reader() as snapshot:
        assert snapshot.revision == original["revision"]
        assert set(snapshot.ids) == set(snapshot.collection.get()["ids"])


def test_model(tmp_path: Path, adapter: OpenRouter, connector: LocalMarkdownConnector) -> None:
    """Changing model requires an explicit complete rebuild even at identical dimensions."""
    db = KnowledgeIndex(adapter, tmp_path / "db")
    first = db.refresh(connector)
    adapter.model = "demo/other"
    with pytest.raises(IndexFailure, match="model_mismatch"):
        db.refresh(connector)
    with pytest.raises(IndexFailure, match="model_mismatch"), db.reader():
        pytest.fail("incompatible cached index")
    second = db.refresh(connector, rebuild=True)
    assert second["revision"] != first["revision"] and second["new_embeddings"] == 1


def test_budget_and_batches(tmp_path: Path, adapter: OpenRouter) -> None:
    """Limit request size, restore order and block dispatch when funds are exhausted."""
    ledger = tmp_path / "cost.json"
    adapter.batch_size = 2
    vectors = adapter.embed(["x", "yy", "zzz"], ledger, "scan")
    assert [v[0] for v in vectors] == [1, 2, 3] and len(adapter.attempts) == 2
    ledger.write_text("10")
    with pytest.raises(IndexFailure, match="budget"):
        adapter.embed(["x"], ledger, "scan")
    assert len(adapter.attempts) == 2


@pytest.mark.parametrize("bad", [[], [0] * DIMENSIONS, [True] * DIMENSIONS,
                                  [float("inf")] * DIMENSIONS, [float("nan")] * DIMENSIONS])
def test_bad_vectors(bad: list[float]) -> None:
    """Reject malformed, nonfinite, nonnumeric or zero vectors."""
    with pytest.raises(IndexFailure):
        validate_vector(bad)


@pytest.mark.parametrize("indices", [[0], [0, 0], [0, 2]])
def test_partial(indices: list[int], tmp_path: Path, adapter: OpenRouter) -> None:
    """Missing, duplicated and out-of-range response indices are terminal."""
    rows = [{"index": i, "embedding": [1] * DIMENSIONS} for i in indices]
    adapter.transport = httpx.MockTransport(lambda req: httpx.Response(
        200, json={"model": "model", "data": rows}))
    with pytest.raises(IndexFailure, match="invalid_response"):
        adapter.embed(["one", "two"], tmp_path / "ledger", "scan")
    assert len(adapter.attempts) == 1


def test_timeout(tmp_path: Path, adapter: OpenRouter, caplog: pytest.LogCaptureFixture) -> None:
    """Bound timeouts and suppress credentials and provider exception content."""
    def fail(request: httpx.Request) -> httpx.Response:
        """Simulate an upstream timeout containing confidential text."""
        raise httpx.ReadTimeout("SECRET")

    adapter.transport = httpx.MockTransport(fail)
    with caplog.at_level(logging.INFO), pytest.raises(IndexFailure, match="transport_failure"):
        adapter.embed(["sensitive input"], tmp_path / "cost", "scan")
    assert len(adapter.attempts) == 2
    assert "SECRET" not in str(vars(caplog.records[-1])) and "SECRET" not in repr(adapter)
    assert "sensitive input" not in caplog.text


def test_identifiers() -> None:
    """Preserve entire case and error identifiers despite adjacent punctuation."""
    assert tokenize("INC-2026-0007, QD-IDX-429. FIN-EXP-3") == [
        "inc-2026-0007", "qd-idx-429", "fin-exp-3"]


def test_offline_corpus(tmp_path: Path, adapter: OpenRouter) -> None:
    """Rehearse the full synthetic snapshot with real storage and no external calls."""
    from scripts.ingest import inspect_index

    db = KnowledgeIndex(adapter, tmp_path)
    report = db.refresh()
    audit = inspect_index(KnowledgeIndex(adapter, tmp_path))
    assert audit["records"] == audit["bm25_records"] == report["records"]
    assert report["new_embeddings"] == audit["unique_texts"] < audit["records"]
    assert db.refresh()["requests"] == 0


def test_damaged_record(tmp_path: Path, adapter: OpenRouter, connector: LocalMarkdownConnector) -> None:
    """An external text or metadata mismatch must block rebuilding a stale BM25."""
    db = KnowledgeIndex(adapter, tmp_path / "db")
    db.refresh(connector)
    with db.reader() as snap:
        snap.collection.update(ids=[snap.ids[0]], metadatas=[{"owner": "unexpected"}])
    with pytest.raises(IndexFailure, match="record_mismatch"), KnowledgeIndex(adapter, db.directory).reader():
        pytest.fail("published data changed")


def test_missing_manifest(tmp_path: Path, adapter: OpenRouter, connector: LocalMarkdownConnector) -> None:
    """H1 prevents writes or cleanup of a populated orphaned collection."""
    db = KnowledgeIndex(adapter, tmp_path / "db")
    db.refresh(connector)
    saved = db.path.read_bytes()
    db.path.unlink()
    source(connector.root / "runbooks/a.md", "RB-AA", "Changed.")
    with pytest.raises(IndexFailure, match="missing_manifest_with_records"):
        db.refresh(connector, rebuild=True)
    assert not db.path.exists() and len(adapter.attempts) == 1
    db.path.write_bytes(saved)
    with KnowledgeIndex(adapter, db.directory).reader() as snap:
        assert set(snap.collection.get()["ids"]) == set(snap.ids)


@pytest.mark.parametrize("scope", ["restricted", "null", "[public_synthetic]"])
def test_private_input(tmp_path: Path, adapter: OpenRouter, connector: LocalMarkdownConnector,
                       scope: str) -> None:
    """H3 blocks the entire batch before any outbound request or budget charge."""
    source(connector.root / "runbooks/a.md", "RB-AA", "PRIVATE", extra=f"access_scope: {scope}")
    db = KnowledgeIndex(adapter, tmp_path / "db")
    with pytest.raises(IndexFailure, match="invalid_scan"):
        db.refresh(connector)
    assert not adapter.attempts and not db.path.exists()
    assert not (db.directory / "spend.json").exists()


def test_scan_freshness(tmp_path: Path, adapter: OpenRouter, connector: LocalMarkdownConnector) -> None:
    """M4 successful no-ops renew scan health, while failed scans cannot do so."""
    from scripts.ingest import inspect_index

    db = KnowledgeIndex(adapter, tmp_path / "db")
    first = db.refresh(connector)
    before = db.path.read_bytes()
    health = db.directory / "scan.json"
    stale = dict(json.loads(health.read_text()), last_successful_scan="2000-01-01T00:00:00+00:00")
    health.write_text(json.dumps(stale))
    assert inspect_index(db)["stale"] is True
    second = db.refresh(connector)
    assert not second["published"] and second["requests"] == 0
    assert db.path.read_bytes() == before and first["revision"] == second["revision"]
    audit = inspect_index(db)
    assert audit["last_successful_scan"] == second["last_successful_scan"] and not audit["stale"]
    assert audit["publication_lag_seconds"] == first["publication_lag_seconds"]
    (connector.root / "postmortems").rmdir()
    with pytest.raises(IndexFailure):
        db.refresh(connector)
    assert inspect_index(db)["last_successful_scan"] == second["last_successful_scan"]


def test_model_allowance(tmp_path: Path, adapter: OpenRouter) -> None:
    """M5 the same remaining balance admits only models with an affordable ceiling."""
    ledger = tmp_path / "ledger"
    ledger.write_text("9.9998")
    adapter.model = "demo/unknown"
    with pytest.raises(IndexFailure, match="unknown_model_cost"):
        adapter.embed(["test"], ledger, "scan")
    adapter.model = "demo/other"
    with pytest.raises(IndexFailure, match="budget_exceeded"):
        adapter.embed(["test"], ledger, "scan")
    assert not adapter.attempts and ledger.read_text() == "9.9998"
    adapter.model = "demo/model"
    adapter.embed(["test"], ledger, "scan")
    assert len(adapter.attempts) == 1


def test_rate_overrun(tmp_path: Path, adapter: OpenRouter, monkeypatch: pytest.MonkeyPatch) -> None:
    """M5 reconcile an unexpectedly expensive response and stop before the next batch."""
    monkeypatch.setitem(MODEL_USD_PER_MILLION, adapter.model, 1.0)
    adapter.batch_size = 1
    ledger = tmp_path / "ledger"
    with pytest.raises(IndexFailure, match="model_cost_exceeded"):
        adapter.embed(["one", "two"], ledger, "scan")
    assert len(adapter.attempts) == 1 and float(ledger.read_text()) == 0.0001


def test_audit_revision(tmp_path: Path, adapter: OpenRouter, connector: LocalMarkdownConnector,
                        monkeypatch: pytest.MonkeyPatch) -> None:
    """M6 a reason-only change publishes once without changing records or spending."""
    from dataclasses import replace

    db = KnowledgeIndex(adapter, tmp_path / "db")
    original = db.refresh(connector)
    old = json.loads(db.path.read_text())
    docs = index.clean_documents(index.load_documents(connector).documents)
    updated = replace(docs[0], changes=(replace(docs[0].changes[0], reason="Revised reason"),
                                        *docs[0].changes[1:]))
    monkeypatch.setattr(index, "clean_documents", lambda sources: (updated, *docs[1:]))
    result = db.refresh(connector)
    assert result["revision"] != original["revision"] and result["requests"] == 0
    assert result["new_embeddings"] == 0 and result["published"]
    after = json.loads(db.path.read_text())
    assert old["records"] == after["records"]
    assert after["transformations"][updated.source.source_path][0]["reason"] == "Revised reason"
    assert not db.refresh(connector)["published"]


def test_timeout_configuration(tmp_path: Path, adapter: OpenRouter) -> None:
    """L1 forwards the configured timeout and rejects invalid bounds before dispatch."""
    def inspect_timeout(request: httpx.Request) -> httpx.Response:
        """Verify all transport phases receive the same explicit timeout."""
        assert set(request.extensions["timeout"].values()) == {2.5}
        return httpx.Response(401)

    adapter.transport = httpx.MockTransport(inspect_timeout)
    adapter.timeout_seconds = 2.5
    with pytest.raises(IndexFailure, match="http_401"):
        adapter.embed(["text"], tmp_path / "ledger", "scan")
    for value in (0, -1, float("inf"), float("nan")):
        adapter.timeout_seconds = value
        with pytest.raises(IndexFailure, match="invalid_configuration"):
            adapter.embed(["text"], tmp_path / "ledger", "scan")
    assert len(adapter.attempts) == 1


def test_attempt_retention(tmp_path: Path, adapter: OpenRouter, connector: LocalMarkdownConnector) -> None:
    """L2 scheduled cycles retain one run of events without counting past charges."""
    db = KnowledgeIndex(adapter, tmp_path / "db")
    for number in range(4):
        source(connector.root / "runbooks/a.md", "RB-AA", f"Update {number}")
        result = db.refresh(connector)
        assert len(adapter.attempts) == result["requests"] == 1
        assert result["tokens"] == 8 and result["cost"] == 0.0001
    assert db.refresh(connector)["cost"] == 0


def test_publication_diagnostics(tmp_path: Path, adapter: OpenRouter, connector: LocalMarkdownConnector,
                                 monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    """L3 identify failed publication without leaking exception details or losing data."""
    db = KnowledgeIndex(adapter, tmp_path / "db")
    original = db.refresh(connector)
    source(connector.root / "runbooks/a.md", "RB-AA", "Changed")

    def refuse_write(path: Path, value: object) -> None:
        """Simulate a filesystem error containing a sensitive path."""
        raise OSError("SECRET")

    monkeypatch.setattr(index, "atomic_json", refuse_write)
    with pytest.raises(IndexFailure, match="manifest_publication_failed"):
        db.refresh(connector)
    assert "SECRET" not in caplog.text and caplog.records[-1].correlation_id
    with KnowledgeIndex(adapter, db.directory).reader() as snap:
        assert snap.revision == original["revision"]
    db.path.write_text("SECRET")
    with pytest.raises(IndexFailure, match="invalid_manifest"):
        db.refresh(connector)


@pytest.mark.parametrize("marker", [
    "password: sample-value", "OPENROUTER_API_KEY = sample-value",
    '{"access_token": "sample-value"}', "Bearer synthetic-marker",
    "-----BEGIN PRIVATE KEY-----", "https://demo:sample-value@example.invalid",
    "sk-" + "example-only", "SECRET",
], ids=["password", "assignment", "json", "bearer", "pem", "url", "prefix", "configured"])
def test_credential_screening(marker: str, tmp_path: Path, adapter: OpenRouter,
                              caplog: pytest.LogCaptureFixture) -> None:
    """A marker in the last batch blocks even the first request and stays out of logs."""
    adapter.batch_size = 1
    adapter.transport = httpx.MockTransport(lambda _: pytest.fail("Unexpected HTTP request"))
    ledger = tmp_path / "cost"
    with pytest.raises(IndexFailure, match="^embedding_blocked_credential$"):
        adapter.embed(["A safe observation.", marker], ledger, "synthetic-scan")
    assert not adapter.attempts and not ledger.exists()
    event = caplog.records[-1]
    assert event.correlation_id == "synthetic-scan" and event.cost == 0
    assert marker not in str(vars(event)) and adapter.key not in caplog.text


@pytest.mark.parametrize("body", [
    "incident_id,title,description,service", '"incident_id","title"',
    "INC-2041-0139,North,Open,synthetic", 'Example: "INC-2041-0139","North","Open"',
    "INC-2041-0139;North;Open", "INC-2041-0139\tNorth\tOpen",
    "label,count\nexample,42", "~~~csv\nAlpha,Bravo\n~~~",
    "For INC-2041-0100, North, Open, collect evidence. INC-2041-0139,x,y",
], ids=["header", "quoted-header", "row", "quoted-row", "semicolon", "tab",
        "table", "fenced", "mixed-prose"])
def test_csv_screening(body: str, tmp_path: Path, adapter: OpenRouter,
                       caplog: pytest.LogCaptureFixture) -> None:
    """Reject embedded records before a request or reservation, without logging source text."""
    with pytest.raises(IndexFailure, match="^embedding_blocked_csv$"):
        adapter.embed([body], tmp_path / "ledger", "synthetic-scan")
    assert not adapter.attempts and not (tmp_path / "ledger").exists()
    assert body not in str(vars(caplog.records[-1]))


@pytest.mark.parametrize(("body", "extra", "category"), [
    ("Safe observation.", "client_secret: synthetic-marker", "credential"),
    ("Check the path.\n" * 100 + "password: synthetic-marker", "", "credential"),
    ("INC-2041-0100,North,Open,synthetic-marker", "", "csv"),
])
def test_sensitive_refresh_preserves_snapshot(
    tmp_path: Path, adapter: OpenRouter, connector: LocalMarkdownConnector,
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture,
    body: str, extra: str, category: str,
) -> None:
    """An unsafe update cannot publish deletions, refresh freshness or change either index."""
    db = KnowledgeIndex(adapter, tmp_path / "store")
    prior = db.refresh(connector)
    files = [db.path, db.directory / "scan.json", db.directory / "spend.json"]
    before = [p.read_bytes() for p in files]
    folder = connector.root / "runbooks"
    (folder / "a.md").unlink()
    source(folder / "b.md", "RB-BB", body, extra=extra)
    monkeypatch.setattr(adapter, "embed", lambda *_: pytest.fail("Reached embedding adapter"))
    with pytest.raises(IndexFailure, match=f"^embedding_blocked_{category}$"):
        db.refresh(connector)
    assert "synthetic-marker" not in caplog.text
    assert [p.read_bytes() for p in files] == before
    with KnowledgeIndex(adapter, db.directory).reader() as snap:
        assert snap.revision == prior["revision"] and snap.bm25.corpus_size == 2
        assert "net-408" in snap.bm25.idf and snap.collection.count() == 2


def test_safe_embedding_prose(tmp_path: Path, adapter: OpenRouter) -> None:
    """Permit ordinary instructions, incident narratives and adjacent numbered steps."""
    texts = [
        "For INC-2041-0100, North, Open, collect the two observations.",
        "1. Check the active revision, using the approved control.\n"
        "2. Compare the timestamp, then record the observed status.",
        "Check the password policy. Do not paste a token or an API key.",
    ]
    assert len(adapter.embed(texts, tmp_path / "ledger", "scan")) == len(texts)
    assert len(adapter.attempts) == 1
