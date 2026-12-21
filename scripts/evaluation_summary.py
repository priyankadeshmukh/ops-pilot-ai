"""Aggregate immutable checkpoints offline, without loading provider credentials."""

import json
import math
from collections import Counter
from statistics import mean

from scripts.evaluate import MODES, OUTPUT, score

# Cases requiring distinct documents. Q06 accepts either of two identical
# sources, and Q10 can obtain all its evidence from a single guide.
CROSS_DOCUMENT = {2, 4, 7, 9, 11, 12, 14, 15, 16, 17, 19, 20, 21, 23}


def summarize() -> dict:
    """Calculate retrieval, cost and timing metrics from all completed turns.

    Returns:
        Summary by mode and stage. Shared query charges appear once.

    Raises:
        FileNotFoundError: If any checkpoint is missing.
        ValueError: For broken correlations or incomplete usage.
    """
    stages = {"embedding": [], "generation": [], "verification": []}
    modes = {}
    vectors = [json.loads((OUTPUT / f"Q{i:02d}-embedding.json").read_text()) for i in range(1, 25)]
    stages["embedding"] = [e for v in vectors for e in v["events"]]
    for mode in MODES:
        times = []
        metrics = []
        cross = []
        including_embedding = []
        turns = []
        decisions = Counter()
        failures = Counter()
        events = []
        for i, vector in enumerate(vectors, 1):
            row = json.loads((OUTPUT / f"Q{i:02d}-{mode}.json").read_text())
            if (row["embedding"] != (None if mode == "bm25" else vector["correlation"])
                    or any(e["correlation_id"] != row["correlation"] for e in row["trace"])):
                raise ValueError("Correlations do not match")
            turns.append(row)
            events.extend(row["events"])
            failures[row["validation"]] += 1
            for event in row["events"]:
                stages[event["stage"]].append(event)
            decisions.update(e["decision"] for e in row["trace"]
                             if e["event"] == "candidate" and e["selected_rank"] is None)
            times.append(row["service_ms"])
            vector_ms = sum(e["latency_ms"] for e in vector["events"]) if mode != "bm25" else 0
            including_embedding.append(row["service_ms"] + vector_ms)
            if score(i, row["refs"]) != row["scores"]:
                raise ValueError("Scoring drift")
            if row["scores"]:
                metrics.append(row["scores"])
                if i in CROSS_DOCUMENT and row["scores"]["recall"] == 1:
                    cross.append(i)
        modes[mode] = dict(
            **{key: mean(m[key] for m in metrics) for key in ("precision", "recall", "rr")},
            complete_cross_document=cross,
            reconstructed_p95_ms=sorted(including_embedding)[math.ceil(.95 * len(times)) - 1],
            complete=sum(m["found"] == m["required"] for m in metrics),
            multi=sum(m["required"] > 1 for m in metrics),
            multi_complete=sum(m["required"] > 1 and m["found"] == m["required"] for m in metrics),
            group_hits=sum(m["found"] for m in metrics), groups=sum(m["required"] for m in metrics),
            decisions=dict(decisions), validation=dict(failures), states=dict(Counter(t["state"] for t in turns)),
            mean_service_ms=mean(times), p95_service_ms=sorted(times)[math.ceil(.95 * len(times)) - 1],
            retrieval_mean_ms=mean(t["retrieval_ms"] for t in turns),
            requests=len(events), cost=sum(e["cost"] for e in events),
            input=sum(e["input_tokens"] for e in events), output=sum(e["output_tokens"] for e in events))
    totals = {}
    for stage, events in stages.items():
        if any(e.get("estimated") or e["cost"] is None for e in events):
            raise ValueError("Unconfirmed spending")
        totals[stage] = dict(requests=len(events), cost=sum(e["cost"] for e in events),
                             input=sum(e.get("input_tokens", e.get("tokens")) for e in events),
                             output=sum(e.get("output_tokens", 0) for e in events),
                             latency_ms=sum(e["latency_ms"] for e in events))
    return dict(modes=modes, stages=totals)


if __name__ == "__main__":
    print(json.dumps(summarize(), indent=2))
