# Week 2 final evaluation

**One fully correct LLM answer in 24 questions.** The simplified architecture released seven generated answers. Three were incomplete and three contained material errors. All seven passed automated verification. **Q09 is the clearest operational risk** because it suggested isolating an attachment and considering replay without first establishing recurrence.

Retrieval supplied all required evidence on **21 of 23 scorable questions**, including every question with a material error. The final system made more evidence visible to readers. The results do not support relying on generated recommendations without source review.

## What the user received

| Delivery path | Count | Assisted assessment |
|---|---:|---|
| Verified LLM synthesis | 7 | Fully correct Q13. Partial Q01, Q19, Q21. Incorrect Q03, Q08, Q09. |
| Labelled evidence only | 10 | Five correct and useful with all required groups. Five useful but incomplete. Zero generation credit. |
| Deterministic answers | 4 | Correct Q04, Q17, Q24. Partial Q05. No chat calls. |
| Clarification | 3 | Correct first questions Q11 and Q23. Q22 appropriately requested the agreement but omitted the explicit evidence gap. |
| Standalone insufficient or error | 0 | No empty refusal or failed request. |

The model reached generation on 18 turns. **1/7 released syntheses (14.3%), 1/18 generation attempts (5.6%) and 1/24 planned questions (4.2%)** produced a fully correct LLM answer. Under the [original strict rubric](week2_evaluation.md#assisted-answer-review), the end-to-end result was **6/24 correct (25%)**, including three correct local answers and two correct clarifications. Five additional turns were partial, three materially wrong and ten evidence only. These categories are mutually exclusive.

### Abstention and fallback

- **Explicit abstentions** — zero justified and zero unnecessary standalone `insufficient` responses. Q22 was recorded as a clarification. It appropriately withheld the unknown contractual SLA and penalty. Q21 appropriately withheld the missing measurements inside a partial generated answer. Neither supplied all requested next steps. No unavailable numeric value was invented.
- **Clarifications** — all three requests for additional information were justified. Q11 and Q23 needed the operation and full identifier. Q22 needed the agreement. No follow-up answers were evaluated.
- **Withheld synthesis** — all ten fallback questions had complete evidence groups in the packed context. Seven could support a substantive answer or safe decision (Q06, Q07, Q12, Q15, Q16, Q18, Q20). Three could support targeted clarification (Q02, Q10, Q14). These are ten missed response opportunities. The rejected drafts were not retained, so the number of unnecessary *draft rejections* cannot be determined. A rejection code alone does not prove that a specific draft was safe.
- **Operational completeness** — zero fully correct generated procedures or decisions on the seven original operational questions. Six showed evidence only and Q09 was incorrect. Three of those six fallbacks contained all required groups (Q06, Q12, Q18). Even a complete source display leaves the decision to the reader.

## All 24 outcomes

Groups are found/required in the packed context. For evidence-only rows the second fraction shows groups actually **displayed**. A complete fallback requires faithful source reproduction, relevance to the decision and all required groups. It is never counted as a generated answer. Time is measured service latency in seconds. Trace prefixes identify the private checkpoints.

| Q | Delivery and assessment | Groups | Finding against the [reviewer reference](knowledge_base_ground_truth.md) | Seconds | Trace |
|---|---|---:|---|---:|---|
| Q01 | LLM · partial | 3/3 | Correct stale-key explanation. Missing R17/R18 comparison and refresh with new-session verification. | 3.87 | `6b37300c` |
| Q02 | Evidence · complete | 3/3 → 3/3 | Hostname, clean profile, callback result and both key-refresh prerequisites were visible. No interactive clarification. | 3.70 | `3be900f2` |
| Q03 | LLM · incorrect | 1/1 | Named Access Operations instead of the portal owner. TG-LG B2 routes the alias pair to the portal owner. | 3.07 | `60321a52` |
| Q04 | Local · correct | 2/2 | Kept the cause unconfirmed and paged Access Operations and the incident commander. P1 was implicit. | 0.07 | `5f4e712c` |
| Q05 | Local · partial | 1/1 | Separated resolved and pending incidents. Omitted waiting renewals and active/idle lease checks. | 0.04 | `79d1f967` |
| Q06 | Evidence · complete | 1/1 → 1/1 | RB-QD Q2 prohibits replay and gives the acknowledgement handoff to Messaging Support. | 2.08 | `78c1449e` |
| Q07 | Evidence · partial | 3/3 → 1/3 | RB-QD Q4 contains the acceptance, age, ramp and stop controls. The historical explanation of misleading first success was absent. | 2.00 | `a5a5b274` |
| Q08 | LLM · incorrect | 3/3 | Correct saturation and recovery narrative followed by unsupported normal-rate recovery. Omitted slot counts, 780 seconds and key times. | 6.23 | `7e4aee97` |
| Q09 | LLM · incorrect | 3/3 | Distinguished indexing from mail but advised isolation too early. Omitted same-partition checks, three attempts and the open case. | 4.55 | `b1e652f3` |
| Q10 | Evidence · complete | 3/3 → 3/3 | Saved-edit, search and mail paths were visible. The identical RB-QD Q2 is a valid alternative. | 3.11 | `6213b5cf` |
| Q11 | Clarify · correct | 3/5 | Asked for the service, operation and full code before any lock change. | 0.07 | `4b28970f` |
| Q12 | Evidence · complete | 4/4 → 4/4 | Displayed the pending handoff, paired readings, owner and writer checks, approval, one replacement, verification and stop rules. | 3.78 | `680733e9` |
| Q13 | LLM · correct | 4/4 | Identified EV-RUN-72, replacement manifest and matching sample restore. Both requested parts answered. Historical case number omitted. | 3.09 | `72f18d5a` |
| Q14 | Evidence · partial | 4/4 → 2/4 | Allocation, holds and preview were visible. Missing the network-side local control and paired comparison. | 2.74 | `fc977161` |
| Q15 | Evidence · partial | 3/3 → 2/3 | Showed the current null-marker rule and change date. Omitted the old contract’s allowance for omission. | 3.16 | `c120679f` |
| Q16 | Evidence · partial | 4/4 → 3/4 | Showed receipt hold, preview and original-key replay. Omitted RB-RL L4 reconciliation. | 2.60 | `65207ef8` |
| Q17 | Local · correct | 4/4 | Named RL-BT-884 and the mapping repair. Kept the second incident open with immediate escalation. | 0.07 | `a7fc1737` |
| Q18 | Evidence · complete | 1/1 → 1/1 | RB-RL L5 covers commit verification, blocking reconciliation and escalation without resubmission. | 1.65 | `03f5afb7` |
| Q19 | LLM · partial | 3/3 | Correct team and resolver topic. Omitted cold lookup and key-refresh caution. Cited historical ownership for current priority. | 2.80 | `5c0552bb` |
| Q20 | Evidence · partial | 2/2 → 1/2 | Displayed profile controls, fifteen-minute verification and rollback. Missing TG-DR D2’s five-minute paired capture. | 2.85 | `9d741d30` |
| Q21 | LLM · partial | 2/2 | Withheld both numbers. Omitted open status and request for the missing sheet and approved profile. The delta field is blank. | 3.58 | `723ac5ac` |
| Q22 | Clarify · partial | N/A | Requested the applicable agreement without explicitly saying both SLA and penalty were unavailable. | 1.22 | `5c6c8896` |
| Q23 | Clarify · correct | 1/3 | Requested service, operation and full code before distinguishing the two 408 paths. | 0.06 | `80bb11f4` |
| Q24 | Local · correct | 2/2 | Distinguished an absent owner from operational involvement. The Q3 citation misses the front matter. | 0.04 | `73ba9078` |

## Release quality and material errors

| Assisted measure | LLM synthesis | Local answers | Combined factual responses |
|---|---:|---:|---:|
| Supported assertion blocks | 3/7 (42.9%) | 10/10 | 13/17 (76.5%) |
| Supported citation pairs | 9/14 (64.3%) | 9/10 | 18/24 (75.0%) |
| Displayed references present in context | 14/14 | 10/10 | 24/24 |
| Responses with a material error | 3/7 | 0/4 | 3/11 |

**Faithfulness missed the 95% target.** The original rubric counts one displayed assertion block ending in a citation cluster. A compound block fails if a material component lacks support. The simplified renderer appends all citations at the end, so each LLM answer is a single block. This makes comparison with earlier per-claim layouts sensitive to formatting. Clarification and source dumps add no factual denominator. This is an assisted review of released outputs against the cited sources, with no extra judge calls or independent adjudication.

**Three material errors passed verification.**

1. **Q03, wrong escalation.** [TG-LG B2](../data/knowledge_base/troubleshooting/TG-LG.md) directs the operator to the portal owner. The model took the guide owner's identity as issue ownership. The reference exists but fails support.
2. **Q08, invented completion.** [PM-QD Q1–Q3](../data/knowledge_base/postmortems/PM-QD.md) establish the affected service, limited digest restart and backlog clearance. The answer claimed staged resumption of alert processing and a return to normal rates. Q3 recommends a staged restart. A recommendation is not a record of execution. Q3 fails for that attribution. Q1 and Q2 support the incident context and observed timeline.
3. **Q09, premature intervention.** [TG-QD Q3](../data/knowledge_base/troubleshooting/TG-QD.md) requires a repeated reference at the head of three attempts and confirmed recurrence before quarantine and replay. The released advice omitted those gates. Its contrasting digest-pause rule also dropped the worker-share threshold, paired samples and duty-lead control in [RB-QD Q3](../data/knowledge_base/runbooks/RB-QD.md). Both pairs fail for operational scope.

**Other scoring judgments.** Q19 identifies the correct team, so it earns partial correctness. Its categorical first-check attribution goes beyond [PM-DR D1](../data/knowledge_base/postmortems/PM-DR.md), which records who owned the previous incident. That pair and the compound faithfulness unit fail. D2 supports the resolver evidence. This is a support gap without a wrong destination. For Q21, absence is interpreted within the handoff worksheet, consistent with the baseline. Q24's missing owner is supported by metadata, but the displayed section does not establish it. These judgments account for all failed pairs.

**Source-only responses.** An offline comparison matched all 24 displayed excerpts and their section labels to the exact packed passages. The ten responses displayed **21/28** required groups, despite having all 28 available. Q02, Q06, Q10, Q12 and Q18 were complete. Q07, Q14, Q15, Q16 and Q20 were incomplete. The blocking codes were `missing_prerequisite` (4), `changed_prohibition` (3), `incident_output` (1), `unsupported_quantity` (1) and `missing_approval` (1). No rejected text was used in scoring.

## Evaluation cycles

### Full runs

| Cycle and mode | P@5 | Recall@5 | MRR@5 | All groups | Correct overall | Fully correct / released LLM | Material errors | Service p95 | Chat USD |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Baseline dense | .304 | .579 | .715 | 5/23 | 5/24 | 3/5 | 2 | 4.62 s | 0.0196788 |
| Baseline BM25 | .304 | .621 | .906 | 7/23 | 6/24 | 3/8 | 3 | 4.09 s | 0.0206720 |
| Baseline hybrid RRF | .348 | .699 | .857 | 9/23 | 5/24 | 2/5 | 1 | 4.94 s | 0.0220208 |
| Baseline quality | .470 | .874 | .848 | 15/23 | 5/24 | 1/6 | 2 | 4.31 s | 0.0188172 |
| Second quality | .522 | .954 | .826 | 21/23 | 5/24 | No LLM release | 0 | 5.97 s | 0.0237456 |
| **Final quality** | **.522** | **.954** | **.826** | **21/23** | **6/24** | **1/7** | **3** | **4.55 s** | **0.0160740** |

The [96-run baseline](week2_evaluation.md) cost $0.08119606 including shared query embeddings. Its per-mode generated counts above join the original grades to the release codes. The [second quality cycle](week2_quality_cycle.md) released only local factual answers. The final cycle gained one strict success over each prior quality run. Its one fully correct synthesis was Q13, while baseline quality's was Q06. The final result ties baseline BM25 for strict overall correctness. A one-question difference on this small repeated set is weak evidence of general improvement.

### Targeted investigations

These repeated Q06/Q08/Q12 checks are separate from full runs. None produced a fully correct synthesis across the three questions.

| Stage | Outcome | USD |
|---|---|---:|
| First validation smoke | Two withheld, Q08 schema error | 0.0035764 |
| [Transient diagnostic replay](week2_validation_diagnostics.md) | Q06 unrelated branch, Q08 claim count, Q12 privacy | 0.0020516 |
| Corrected prompts | All three withheld after local checks | 0.0041196 |
| [Exact excerpt contract](week2_excerpt_validation.md) | All three withheld after role, span or screening failures | 0.0055744 |
| [Passage IDs](week2_passage_validation.md) | Q06 and Q12 evidence only. Q08 released with an unsupported recovery claim | 0.0030180 |

The [earlier challenge audit](week2_real_world_challenges.md) and [offline corrections](week2_challenge_corrections.md) document component checks and a prior incomplete restart response. They provide safety context but no comparable 24-question generation score.

## Retrieval, latency and expenditure

The [frozen scorer](../scripts/evaluate.py) measured packed context on 23 questions. Q22 has no authoritative passage. Precision divides distinct matching groups by five even when fewer passages were supplied. Recall and reciprocal first-hit rank are macro averages. Equivalent sources earn one hit. Complementary groups each require coverage.

- **Precision@5 52.17%, recall@5 95.36%, MRR@5 0.8261.** Found 60/64 groups. Completed 17/19 multi-section questions and 12/14 cross-document questions. Q11 missed two groups and Q23 missed two. Both received appropriate clarification.
- The final packed chunk IDs and scores matched the offline rehearsal and the second quality cycle for all 24 questions. Candidate traces recorded 71 context-limit, 61 unrelated-case and 54 weak-overlap exclusions. These count candidate events, not question failures.
- Mean local retrieval was 60.9 ms. Cached-vector service latency averaged 2.35 s, median 2.77 s, p95 4.55 s and maximum 6.23 s. The 18 provider-bound turns averaged 3.11 s. The seven released syntheses averaged 3.88 s. P95 uses the 23rd ordered time of 24. The measured service stayed below 10 s. Streamlit display and new embedding time were excluded, so the end-to-end target remains unverified.

| Stage | Requests | Input tokens | Output tokens | HTTP time sum | Actual USD |
|---|---:|---:|---:|---:|---:|
| Cached vectors | 0 | 0 | 0 | 0 s | 0 |
| Generation | 18 | 25,567 | 2,030 | 46.03 s | 0.0134748 |
| Verification | 7 | 6,218 | 70 | 8.51 s | 0.0025992 |
| **Total** | **25** | **31,785** | **2,100** | **54.54 s** | **0.0160740** |

All 25 requests succeeded. No retries or estimated charges. The shared ledger increased from $0.12590316 to $0.14197716, within the $0.63 run reservation and $10 project budget.

## Architectural learnings and remaining limits

1. **Evidence availability and delivery diverge.** All ten fallbacks started with complete retrieval, but five dropped complementary evidence before display. Q20 illustrates the gap between a recovery runbook and the paired measurement instructions it references.
2. **Simpler generation improved release volume.** Stable passage IDs removed the model's sentence-index task. The separate evidence state makes useful recovery visible without inflating generated-answer accuracy. Long excerpts still require operator interpretation.
3. **The verifier missed consequential errors.** All seven submitted drafts passed. Three contained material errors. Document ownership, historical plans and prerequisites need particular scrutiny. Q08 repeated a known error from the passage-ID smoke test.
4. **Evidence-only safety remains bounded.** The source display warns that it does not authorise changes. Authentic text alone cannot establish applicability. Incomplete source displays must not be used as complete procedures.
5. **Scope of evidence.** This is one serial run over the same synthetic corpus and questions, without follow-up interactions, independent adjudication or an unseen test set. Repeated development exposure and small denominators limit generalisation.

## Run integrity

310 offline tests passed before dispatch. The existing [quality runner](../scripts/evaluate_quality.py) used a separate output directory, `data/private/week2_final_evaluation/`, with a frozen baseline, input digests, 24 offline and 24 live checkpoints. Revision `885fa8850e6939206606cb5d07848b7ca9eace55c2f6e73eb4a5e5787fb4497d` held 60 chunks across 15 sources. The 24 original 1,536-dimensional `openai/text-embedding-3-small` vectors were replayed. OpenRouter used `openai/gpt-4.1-mini`, temperature zero, no retries, dense and BM25 depth 10 each, RRF constant 60, five final passages, a 12,000-unit context bound and output caps of 600 and 128 tokens.

All 24 correlation IDs were unique. Trace events matched their turn IDs. Checks found no full evaluation questions or released answers in traces and no configured key in checkpoints. The private checkpoints intentionally include released synthetic output. The reviewer answers were used only offline. Previous results, source documents, the active manifest and implementation files were checked by checksum. No implementation or scoring changes were made.
