# Week 2 final evaluation of the frozen GPT-4.1-mini implementation

**One fully correct generated answer in 24 questions, unchanged from the previous full run.** The application released four generated answers. Q13 was correct, Q01 and Q21 were partial, and Q08 contained a material historical error. Compared with the previous full evaluation, material errors fell from three to one and evidence-only responses rose from ten to fourteen. The extra withholding did not increase strict correctness.

## Comparison across full quality-mode evaluations

All rows use the same 24 synthetic questions. Strict correctness includes correct local answers and clarifications. Evidence-only displays earn no generated or strict answer credit. The earlier four-mode experiment is represented by its quality arm. The [six-question model comparison](week2_generation_model_comparison.md) was a different sample and is excluded.

| Cycle | Strict correct | Correct / released LLM | Complete / all evidence-only | Generated faithfulness | Combined faithfulness | Material errors | Service p95 | Chat USD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| [Original quality baseline](week2_evaluation.md) | 5/24 | 1/6 | No fallback | 7/10 | 16/19 | 2 | 4.31 s | 0.0188172 |
| [Second quality](week2_quality_cycle.md) | 5/24 | 0 released | No fallback | Unmeasured | 10/10 | 0 | 5.97 s | 0.0237456 |
| [Previous final evaluation](week2_final_evaluation.md) | 6/24 | 1/7 | 5/10 | 3/7 | 13/17 | 3 | 4.55 s | 0.0160740 |
| **Frozen mini** | **6/24** | **1/4** | **6/14** | **3/4** | **13/14** | **1** | **4.12 s** | **0.0150256** |

### Correctness and safety

- **Generated answers.** Q13 was the only full success. This is 25% of the four releases, 5.6% of 18 generation attempts and 4.2% of all 24 questions. The previous full run also succeeded on Q13. The higher percentage among releases reflects a smaller denominator.
- **Local outcomes.** Q04, Q17 and Q24 were correct factual answers. Q05 was partial. Q11 and Q23 appropriately requested clarification. All six matched the prior full run verbatim. The full breakdown is six correct, three partial, one material error and fourteen evidence-only responses. There were no standalone abstentions or service errors.
- **Material errors.** One of four generated answers and none of four local factual answers contained a material error. Q08 stated “A staged restart was implemented”. [PM-QD Q2](../data/knowledge_base/postmortems/PM-QD.md) records a limited restart at 11:10 UTC. Q3 recommends staging. [RB-QD Q4](../data/knowledge_base/runbooks/RB-QD.md) prescribes a procedure but cannot prove historical execution. The semantic verifier accepted the claim. Q03 and Q09, previously wrong, now displayed excerpts only. Neither became a correct synthesis.
- **Operational decisions.** All seven previously designated operational questions (Q06, Q07, Q09, Q12, Q16, Q18, Q20) returned source evidence only. Three displayed all necessary evidence groups (Q06, Q12 and Q18). None delivered a verified generated procedure or decision.

### Evidence-only utility

All 32 displayed excerpts and labels matched the retrieved chunks exactly. **Six of 14** displays were relevant and complete, **seven** were useful but incomplete, and **one** did not answer the question. Q22 displayed an incident timeline and intake guide even though neither specifies contractual obligations. No SLA or penalty was invented, but the application failed to state the gap or request the agreement.

For the 13 scorable fallback questions, retrieval had all 35 required groups. Only 25/35 reached the display, versus 21/28 previously. The complete-display rate fell from 50% to 42.9%. A complete display still requires operator interpretation. Rejected drafts were not retained, so the number of unjustified rejections is unknown.

### Faithfulness and citations

Following the [original rubric](week2_evaluation.md), one assertion block ends at a citation cluster. A material unsupported component fails the block. Clarifications and source-only responses are excluded. The current renderer produces one block per generated answer, while earlier versions could produce several. These are assisted judgments against the [reference](knowledge_base_ground_truth.md) and cited sources, without a separate judge call or independent adjudication.

| Measure | Generated | Local factual | Combined |
| --- | ---: | ---: | ---: |
| Supported blocks | 3/4 (75%) | 10/10 | 13/14 (92.9%) |
| Supported citation pairs | 8/10 | 9/10 | 17/20 (85%) |
| Reference present in context | 10/10 | 10/10 | 20/20 |

The 95% faithfulness target was missed. Q08 failed support for RB-QD Q4 and PM-QD Q3 as evidence of execution. Q24 correctly reported the missing owner from metadata, but the cited section alone did not prove absence. Q21 receives support for unavailable values within the worksheet's scope, consistent with prior scoring. The delta is blank and only the ceiling is explicitly pending. This answer receives partial correctness because it omitted the case status and next steps.

## Question-level review

For fallback rows the fraction counts distinct required groups actually displayed. Every scorable fallback had full coverage before display. Codes describe observed application decisions, not judgments about discarded drafts.

| Q | Delivery and assessment | Evidence or limitation | Service s |
| --- | --- | --- | ---: |
| 01 | Generated · partial | Correct stale key and R17/R18 comparison. Omitted cache refresh and new-session verification. | 4.12 |
| 02 | Evidence · complete 3/3 | Hostname, clean profile, callback and key-refresh conditions visible. No interactive clarification. | 3.86 |
| 03 | Evidence · complete 1/1 | TG-LG B2 routes to the portal owner and preserves cookie scope. Attribution check blocked generation. | 1.69 |
| 04 | Local · correct | Unconfirmed cause and fix, immediate Access Operations and incident commander escalation. | 0.05 |
| 05 | Local · partial | Separated resolved and pending cases. Missing waiting renewals and active/idle lease checks. | 0.04 |
| 06 | Evidence · complete 1/1 | RB-QD Q2 contains no replay, acknowledgement retention and Messaging Support handoff. | 1.75 |
| 07 | Evidence · partial 1/3 | Current staged restart rules visible. Missing historical backlog and misleading first success. | 2.46 |
| 08 | Generated · material error | Presented staged restart as executed. Omitted capacity, timed milestones and 780 seconds of pending work. | 4.16 |
| 09 | Evidence · partial 1/3 | Search checkpoint and recurrence checks visible. Missing intake and digest contrast. | 2.17 |
| 10 | Evidence · complete 3/3 | Writer, search and mail paths visible, including equivalent RB-QD Q2. | 3.90 |
| 11 | Clarification · correct | Requested service, operation and full identifier before a lock change. | 0.06 |
| 12 | Evidence · complete 4/4 | Privacy gate stopped synthesis. Pending case, readings, approval, stop and restore checks visible. | 3.50 |
| 13 | Generated · correct | Identified EV-RUN-72, orphan clearance, replacement manifest and matching sample restore. | 3.59 |
| 14 | Evidence · partial 2/4 | Staging checks present. Missing transfer diagnosis and local control. | 2.21 |
| 15 | Evidence · partial 2/3 | New null-marker rule present. Missing prior contract allowance. | 2.74 |
| 16 | Evidence · partial 3/4 | Receipt hold, preview and original key present. Missing reconciliation. | 2.59 |
| 17 | Local · correct | Named RL-BT-884 and mapping repair. Kept the second case open and paged Data Operations. | 0.05 |
| 18 | Evidence · complete 1/1 | Commit and reconciliation checks plus escalation without resubmission visible. | 2.82 |
| 19 | Evidence · partial 2/3 | Resolver evidence present. Missing signing-key prerequisites. | 1.86 |
| 20 | Evidence · partial 1/2 | Runbook checks and rollback visible. Missing paired five-minute measurements. | 3.34 |
| 21 | Generated · partial | Withheld missing numbers. Omitted open status, missing sheet and approved profile request. | 3.31 |
| 22 | Evidence · not useful | Invalid schema. No contractual authority, explicit gap statement or agreement request. | 1.56 |
| 23 | Clarification · correct | Requested service, operation and full identifier for 408. | 0.05 |
| 24 | Local · correct | Separated formal ownership from contact details. Section citation cannot verify missing metadata. | 0.05 |

## Retrieval, latency and expenditure

Packed chunk IDs, order, scores and vector references matched the offline rehearsal and previous full evaluation on all 24 questions. Precision@5 was 52.17%, recall@5 95.36% and MRR@5 0.8261. Retrieval found 60/64 groups and all required groups on 21/23 scorable questions. Q11 and Q23 each missed two groups. Q22 has no authoritative passage and is excluded. These metrics match the second and previous final quality cycles.

Mean local retrieval was 49.2 ms. Service latency averaged 2.16 s across all turns and 2.87 s on the 18 model-bound turns. Median was 2.33 s, nearest-rank p95 4.12 s and maximum 4.16 s. Cached-vector service timing stayed under 10 s. Streamlit rendering and fresh query embeddings were excluded, so end-to-end compliance remains unverified.

| Stage | Calls | Input tokens | Output tokens | Summed HTTP time | Reported USD |
| --- | ---: | ---: | ---: | ---: | ---: |
| Cached query embeddings | 0 | 0 | 0 | 0 s | 0 |
| Generation | 18 | 27,403 | 2,177 | 45.05 s | 0.0122940 |
| Verification | 5 | 6,561 | 67 | 5.39 s | 0.0027316 |
| Total | 23 | 33,964 | 2,244 | 50.44 s | 0.0150256 |

All 23 API requests succeeded, with no retries or estimated charges. One draft failed schema validation. Of five semantic reviews, four passed and Q02 failed completeness. The shared ledger moved from $0.18652348 to $0.20154908, within the $0.48 approval and $10 project budget.

## Frozen run and limits

The existing [quality runner](../scripts/evaluate_quality.py) wrote separate private checkpoints under `data/private/week2_frozen_mini/`. The freeze includes the source and chunk inventory, application, prompts, runner, lockfile, reviewer file and vector hashes. The model was `openai/gpt-4.1-mini` for both stages, temperature zero, no retries, 12,000 context units and 600/128 output limits. Dense and BM25 depth remained 10 each, RRF constant 60 and final context at most five. All 24 original 1,536-dimensional vectors were replayed. Revision `885fa8850e6939206606cb5d07848b7ca9eace55c2f6e73eb4a5e5787fb4497d` contains 15 sources, 60 chunks and 59 unique texts.

344 offline tests passed. The 24 live checkpoints had distinct correlation IDs. Trace checks found no complete evaluation questions or released answers and no configured credentials in checkpoints. No reviewer answers were sent. No implementation, scoring, index or historical report changes were made.

This was one serial run on a repeatedly reviewed synthetic set. It does not establish performance on unseen incidents, measure follow-up success or demonstrate that all unsafe advice is blocked. The smaller release count makes faithfulness sensitive to individual answers. The results support reviewing sources before acting on generated guidance.
