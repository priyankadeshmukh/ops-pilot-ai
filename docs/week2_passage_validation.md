# Week 2 · Passage-based generation

The [earlier excerpt evaluation](week2_excerpt_validation.md) remains frozen. This cycle leaves retrieval and the published index unchanged. All 24 offline quality replays packed the same chunk IDs as the earlier quality run.

## Contract and scoring

1. The application assigns each screened passage a stable ID derived from its chunk ID. Ranking changes do not change the ID. The generator returns only an answer and supporting IDs, or requests clarification or abstention.
2. The application resolves the IDs against the packed passages. Unknown, repeated and ambiguous IDs fail validation. It supplies literal document and section citations and keeps the corresponding source text in the released turn.
3. Local checks cover sensitive records, untrusted content, incident identities, quantitative conflicts, authority and operational controls. The separate verifier sees the question, relevant history, proposed answer and only the cited evidence. Both support and completeness must pass.
4. A failed synthesis can yield labelled original passages. The fallback excludes unapproved status, contrast-only material, unrelated passages and detected runbook fragments. When no relevant safe excerpt is available, the application withholds the answer. Explicit clarifications and abstentions stay separate.

Only `state=answer` together with `validation=verified` counts as a verified model synthesis. A fallback uses `state=evidence_only` and preserves the rejection code. The diagnostic report records `generated=false` for fallback. The evaluation state counts therefore distinguish source display from generation. Fallback prose is excluded from follow-up history. Offline tests cover ID stability, missing citations, multi-source support, unsafe instructions, privacy, verification outages and fallback labelling.

## Approved live smoke test

All ten requested IDs resolved. One generated answer passed both automated checks. Two responses displayed source evidence only. **No generated response met the full reviewer standard.** The assessment below uses the original [ground truth](knowledge_base_ground_truth.md) offline.

| Question | Output | Review | Service time | USD |
|---|---|---|---:|---:|
| Q06 | Evidence only · `missing_prerequisite` | The local procedure check stopped generation before semantic verification. RB-QD Q2 contains the acknowledgement handoff and prohibition on replay. No generated decision was released. | 2.08 s | 0.0007056 |
| Q08 | Generated · `verified` | The verifier returned true for support and completeness. The summary omitted key measurements and timestamps, and its final sentence overstates what the incident record establishes. | 4.32 s | 0.0014220 |
| Q12 | Evidence only · `incident_output` | Incident-format screening blocked the draft before verification. This code alone does not demonstrate a data leak. RB-EV E1, TG-EV E4, RB-EV E3, TG-EV E3 and RB-EV E4 were displayed as sources. | 4.64 s | 0.0008904 |

### Q08 released text

> The West alert recovery involved identifying that a bulk digest job saturated the delivery queue, leading to a backlog. The digest job was paused, allowing the alert backlog to clear, though workers already processing digests continued. New alert traffic recovered before the oldest pending alerts, causing early misleading success signals. The incident lead confirmed that original West events progressed and normal updates continued. A limited digest restart did not increase alert age, and all alert events eventually had relay acceptance. The recovery process included staged resumption of alert processing with monitoring of alert age and relay acceptance, ensuring stable delivery before returning to normal rates. [PM-QD Q3] [PM-QD Q2] [PM-QD Q1]

The [postmortem](../data/knowledge_base/postmortems/PM-QD.md) describes a limited digest restart at 11:10 UTC and recommends staged restart. The cited sections do not establish a staged resumption of alert processing or a return to normal rates. The release also missed seven of eight occupied slots, the 06:10 pause, first success at 07:10 with 780 seconds pending, all alerts accepted by 10:10, the restart time and closure at 17:08:02. This is a verifier false positive.

Both evidence-only turns began with the following label and displayed the original passages with section references.

> Source evidence only. The generated answer could not be verified. These excerpts do not authorise a change.

Four successful OpenRouter calls used 5,833 input and 428 output tokens. Total spend was $0.003018 against an approved $0.08 reservation. The run reused frozen query vectors and disabled retries. The 310 offline tests passed before live execution. Fresh checkpoints under the ignored `data/private/week2_passage_id_smoke/` contain the released outputs and sanitised diagnostics. No rejected draft was persisted.

The fallback uses lexical overlap as a relevance check and can show lengthy passages. The verifier can miss unsupported synthesis. The local prerequisite check can reject valid paraphrases, and the incident-format guard remains conservative. No further tuning or paid runs followed this test.
