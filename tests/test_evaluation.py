"""Test the comparison runner offline, including private restart checkpoints."""

import json
from pathlib import Path

import httpx
import pytest

from scripts.evaluate import MODES, ChatModel, KnowledgeIndex, OpenRouter, questions, run, score
from tests.test_retrieval import _mock
from tests.test_troubleshooting import response


def test_evidence_groups() -> None:
    """An alternative counts once and unrelated or empty positions get no credit."""
    assert score(6, ["RB-QD Q2", "TG-QD Q2"]) == {
        "precision": 0.2, "recall": 1, "rr": 1, "found": 1, "required": 1}
    assert score(12, ["RB-EV E1", "TG-EV E3", "TG-EV E3", "RB-EV E4"]) == {
        "precision": 0.4, "recall": 0.5, "rr": 0.5, "found": 2, "required": 4}
    assert not score(22, ["PM-DR D1"])


def test_offline_resume(tmp_path: Path) -> None:
    """Exercise all arms twice, checking request isolation and no duplicate billing."""
    queries = questions()
    calls: list[str] = []
    prompts: list[str] = []

    def embedding(request: httpx.Request) -> httpx.Response:
        """Count actual transport dispatches to the offline token-hash fixture."""
        calls.extend(json.loads(request.content)["input"])
        return _mock(request)

    def draft(request: httpx.Request) -> httpx.Response:
        """Check that the model receives only the question and approved context."""
        messages = json.loads(request.content)["messages"]
        data = json.loads(messages[1]["content"])
        assert set(data) == {"question", "history", "flags", "evidence"}
        assert not data["history"] and data["question"] in queries
        assert all(item["ref"] and item["text"] for item in data["evidence"])
        prompts.append(data["question"])
        return response({"state": "insufficient"})

    adapter = OpenRouter("openai/text-embedding-3-small", "offline-embedding",
                         retries=0, transport=httpx.MockTransport(embedding))
    model = ChatModel("offline-chat", retries=0, transport=httpx.MockTransport(draft))
    index = KnowledgeIndex(adapter, tmp_path / "index")
    index.refresh()
    calls.clear()
    folder = tmp_path / "checkpoints"
    run(folder, index, model)
    assert calls == queries and prompts
    paths = [folder / f"Q{i:02d}-{mode}.json" for i in range(1, 25) for mode in MODES]
    before = [path.read_bytes() for path in paths]
    for record in map(json.loads, before):
        assert (record["embedding"] is None) == (record["mode"] == "bm25")
        assert record["trace"] and all(event["correlation_id"] == record["correlation"]
                                       for event in record["trace"])
        trace = json.dumps(record["trace"])
        assert all(q not in trace for q in queries)
        assert "offline-chat" not in trace and "offline-embedding" not in trace
        assert not any(k in event for event in record["trace"] for k in ("text", "answer", "prompt"))
    count = len(prompts)
    run(folder, index, model)
    assert calls == queries and len(prompts) == count
    assert [path.read_bytes() for path in paths] == before
    (folder / "baseline.json").write_text("{}")
    with pytest.raises(ValueError, match="changed"):
        run(folder, index, model)


def test_quality_rehearsal(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Reuse synthetic fixture vectors, seal an independent run and prevent live dispatch."""
    import scripts.evaluate_quality as cycle
    from scripts.evaluate import freeze

    original = tmp_path / "original"
    original.mkdir()
    target = tmp_path / "second"
    monkeypatch.setattr(cycle, "OUTPUT", original)
    monkeypatch.setattr(cycle, "CYCLE", target)
    adapter = OpenRouter("openai/text-embedding-3-small", "offline", transport=httpx.MockTransport(_mock))
    index = KnowledgeIndex(adapter, tmp_path / "index")
    index.refresh()
    freeze(index, ChatModel("offline", retries=0), original)
    monkeypatch.setattr(cycle, "KnowledgeIndex", lambda client: KnowledgeIndex(client, index.directory))
    for i, query in enumerate(questions(), 1):
        path = original / f"Q{i:02d}-embedding.json"
        vector, = adapter.embed([query], tmp_path / "ledger.json", str(i))
        path.write_text(json.dumps({"correlation": str(i), "vector": vector}))
        (original / f"Q{i:02d}-quality.json").write_text(json.dumps({"number": i, "embedding": str(i)}))
    before = {p.name: p.read_bytes() for p in original.iterdir()}
    monkeypatch.setattr(httpx.Client, "post", lambda *args, **kwargs: pytest.fail("unexpected call"))
    cycle.run()
    cycle.run()
    checkpoints = list((target / "offline").glob("Q*.json"))
    assert len(checkpoints) == 24 and not (target / "live").exists()
    for path in checkpoints:
        row = json.loads(path.read_text())
        assert not row["events"] and row["mode"] == "quality"
        assert row["scores"] == score(row["number"], row["refs"])
    assert before == {p.name: p.read_bytes() for p in original.iterdir()}
