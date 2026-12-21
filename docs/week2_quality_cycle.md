# Week 2 · First correction cycle

The [original evaluation](week2_evaluation.md) remains the baseline. This follow-up uses quality-filtered hybrid retrieval only. It reuses the original 24 query vectors and the same 60 chunks, answer key, strict scoring function, RRF constant 60, top ten per channel, five-chunk cap, model and token limits. No prompt or retrieval changes were made during the second live run.

## Implementation and evidence

| Finding | Correction | Offline regression |
|---|---|---|
| D01 · Equivalent instructions | [Local checks](../src/answer_checks.py) preserve polarity, comparators, units, action, trigger and sequence while accepting controlled clause movement, number words and comparator variants. | Equivalent prerequisites and thresholds, reversed triggers, altered units, dropped authorisation and rollback. |
| D02 · Applicability | Distinguish history, diagnosis, current actions and narrow conditional follow-ups. Shared controls remain mandatory. A conditional stop cannot justify an extra action. | History alongside a restart rule, scoped branches, common approval and reversed order. |
| D03 · False support | [Answer review](../src/troubleshooting.py) separates statements, checks their own references and independently vetoes unsupported attribution, changes of polarity, conditions, identifiers, numbers and uncertainty. Intact quoted procedures retain sequence and receive local step checks. | Overly permissive verifier fixtures and mixed supported/unsupported claims. |
| D04 · Lost complements | [Quality selection](../src/retrieval.py) prioritises related evidence through report membership, references, control ranges and shared codes. A sibling identifier can supply contrast only. | Filter isolation, symptom variants, same-suffix contrasts, denied change authority. |
| D05 · Excessive refusal | Missing facts can coexist with independent evidence. Partial release requires the verifier's independence assessment and complete source sentences. Action fragments stay blocked. Single-document missing owner metadata is reported explicitly. | Independent facts, unsupported fragments, missing ownership. |
| D06 · Generic follow-up | Task-specific instructions, explicit evidence roles and bounded clarification categories. Only predefined follow-up text can reach the user. | Control question selection and prompt isolation. |
| D07 · Opaque rejections | Separate privacy, schema, reference, procedural and semantic checks. Fixed reason codes are linked to the turn correlation ID. No rejected draft is logged. | Redacted reason tests, invalid outputs and provider failure coverage. |

**251 tests passed** before live execution. The quality rehearsal used the published snapshot and saved vectors without provider dispatch. The [runner](../scripts/evaluate_quality.py) stores the new configuration, offline decisions and live checkpoints under the ignored `data/private/week2_quality_cycle/`. The baseline remains under `data/private/week2_evaluation/`.

## Retrieval comparison

| Strict metric | Original quality | Second quality |
|---|---:|---:|
| Precision@5 | 46.96% | 52.17% |
| Recall@5 | 87.39% | 95.36% |
| MRR@5 | 0.848 | 0.826 |
| Required section groups | 54/64 | 60/64 |
| All required groups | 15/23 | 21/23 |
| All groups across multiple documents | 7/14 | 12/14 |

Q22 has no authoritative answer passage. Q08, Q09, Q12, Q15, Q16 and Q19 each gained one missing group. Q21's first relevant passage moved from first to second, accounting for the MRR decrease. Q11 and Q23 still lacked complete evidence and required clarification. Packed references measure evidence availability only.

## Live outcomes

| Assisted assessment | Original quality | Second quality |
|---|---:|---:|
| Correct | 5/24 | 5/24 |
| Partial / material error / no usable response | 5 / 2 / 12 | 2 / 0 / 17 |
| Answers / clarifications / insufficient | 9 / 2 / 13 | 4 / 3 / 17 |
| Supported released assertion blocks | 16/19 | 10/10 |
| Supported generated assertion blocks | 7/10 | No released claims |
| Supported citation pairs | 17/20 | 9/10 |

All four substantive answers came from local logic. **None of the 18 model drafts produced a released factual answer.** Generated faithfulness remains unmeasured in this run. The reduced number of released answers limits comparisons. One assisted review applied the original rubric without a judge API.

| Questions | Grade | Released result or blocking reason |
|---|---|---|
| Q04, Q17 | C | Separated pending work from confirmed outcomes and retained immediate escalation. |
| Q11, Q23 | C | Asked for the service, operation and full code. |
| Q24 | C | Correctly distinguished missing owner metadata from operational contacts. The metadata supports the fact, but the displayed Q3 citation alone does not. |
| Q05 | P | Correct case distinction, missing lease checks. |
| Q22 | P | Asked for the agreement but omitted an explicit statement that both SLA and penalty are unavailable. |
| Q02, Q06, Q10, Q15, Q16, Q18, Q20 | N | Missing prerequisite. Q06 lost a previously correct answer. |
| Q08, Q14 | N | Missing or contradicted stop condition. |
| Q12, Q21 | N | Incident output privacy guard. |
| Q01, Q03, Q07 | N | Identifier, chronology and relation checks respectively. |
| Q09, Q13, Q19 | N | Unverified action, unsupported quantity and attribution respectively. |

Every N had full required retrieval coverage. Rejection codes identify the blocking check. Without rejected drafts, the checkpoints cannot establish whether each rejection prevented an unsafe answer or blocked a valid paraphrase. Prerequisite scope and privacy decisions need further offline investigation. No safety gate was relaxed after observing results.

## Execution

| Stage | Successful requests | Input / output tokens | USD |
|---|---:|---:|---:|
| Generation | 18 | 24,971 / 3,238 | 0.0151692 |
| Verification | 13 | 20,465 / 244 | 0.0085764 |
| Total | 31 | 45,436 / 3,482 | 0.0237456 |

OpenRouter used `openai/gpt-4.1-mini` with retries disabled. No new embeddings were requested. Spend stayed within the approved $0.63 ceiling. Mean service latency was 3.25 s and p95 was 5.97 s, up from 4.31 s p95. These timings exclude query embedding and Streamlit display.

All 24 live contexts and automated scores matched the offline rehearsal. Each trace matched its unique turn ID. Checks found no full questions in traces or configured key in checkpoints. Baseline checksums, original scoring scripts, source data and published manifest were unchanged.
