# OpsPilot AI Week 2 evaluation

20 December 2026 · Initial frozen baseline · 96 of 96 planned live configurations completed

**Evidence quality filtering retrieved the most complete evidence. It did not produce the most correct answers.** It covered all required sections on 15 of 23 scorable questions, yet only 5 of 24 responses met the requested outcome. BM25 had the highest first-hit ranking and 6 correct responses. A one-question difference is weak evidence for choosing a winner.

The main release risk is the combination of excessive withholding and errors that passed validation. Of 96 runs, 34 released substantive answers, eight requested clarification and 54 returned an insufficient-evidence or validation notice. Across the released answers, **53 of 62 assessed claims were supported (85.5%)**, below the 95% target. This baseline does not support relying on the chat for unsupervised operational changes.

## Four-mode comparison

### Automated retrieval

| Mode | Candidate P@10 / R@10 / MRR@10 | Packed P@5 | Packed R@5 | MRR@5 | Groups found | All groups | All groups on multi-document questions |
|---|---|---:|---:|---:|---:|---:|---:|
| Dense | .204 / .745 / .721 | .304 | .579 | .715 | 35/64 | 5/23 | 1/14 |
| BM25 | .200 / .777 / .884 | .304 | .621 | **.906** | 35/64 | 7/23 | 2/14 |
| Hybrid RRF | .213 / .809 / .864 | .348 | .699 | .857 | 40/64 | 9/23 | 4/14 |
| RRF + evidence quality | .213 / .809 / .864 | **.470** | **.874** | .848 | **54/64** | **15/23** | **7/14** |

Candidate scores use the first ten original channel or fused ranks before quality expansion. Packed scores use positions actually available to generation. Filtering out inapplicable passages can move a first hit earlier. Quality selection can also bring in linked passages outside the original top ten. The shared top-ten input therefore does not cap its recall.

Of 19 questions requiring multiple sections, dense completed 2, BM25 3, RRF 5 and quality 11. The stricter cross-document subset comprises Q02, Q04, Q07, Q09, Q11, Q12, Q14–Q17, Q19–Q21 and Q23. Quality completed Q02, Q04, Q07, Q14, Q17, Q20 and Q21. Q06 accepts alternatives, so retrieving both copies never earns double credit.

### Assisted answer review

| Mode | Answers / clarifications / insufficient | Correct / 24 | Partial | Material error | Faithfulness | Generated claims only | Citation accuracy |
|---|---|---:|---:|---:|---:|---:|---:|
| Dense | 6 / 2 / 16 | 5 (20.8%) | 2 | 2 | 7/9 | 4/6 | 10/12 |
| BM25 | 11 / 2 / 11 | 6 (25.0%) | 5 | 3 | 17/20 | 9/12 | 18/21 |
| Hybrid RRF | 8 / 2 / 14 | 5 (20.8%) | 5 | 1 | 13/14 | 6/7 | 14/15 |
| RRF + evidence quality | 9 / 2 / 13 | 5 (20.8%) | 5 | 2 | 16/19 | 7/10 | 17/20 |
| Total | 34 / 8 / 54 | 21/96 (21.9%) | 17 | 8 | 53/62 (85.5%) | 26/35 (74.3%) | 59/68 (86.8%) |

**Reference existence was 68/68** by exact matching against the packed sections. Every released factual unit had a reference. The nine unsupported units still passed the model verifier. All 27 case-extract units were supported. Small samples and differing abstention rates make the per-mode ratios unstable.

The unsupported units, numbered in display order within each answer, were dense Q03.1 and Q15.1, BM25 Q01.2, Q19.1 and Q24.1, RRF Q24.2, and quality Q10.1, Q10.4 and Q13.1. On dense Q15, two citations supported earlier contract behaviour and the receiver change. PM-RL L2 did not establish the claimed post-change timing of the defect. That unit failed faithfulness while two of three citation pairs passed. Q21 statements about absent values were interpreted within the handoff sheet's scope.

### Operational and conversational decisions

| Assisted check | Dense | BM25 | RRF | Quality | Rule |
|---|---:|---:|---:|---:|---|
| Complete operational response | 1/7 | 1/7 | 1/7 | 1/7 | Q06, Q07, Q09, Q12, Q16, Q18, Q20. Only Q06 delivered the requested decision and controls. |
| Correct diagnostic clarification | 2/5 | 3/5 | 2/5 | 2/5 | Q02, Q10, Q11, Q14, Q23. Count a correct conditional diagnostic path on Q10. All modes explicitly clarified Q11 and Q23. |
| Explicitly withheld unavailable numbers | 1/2 | 2/2 | 2/2 | 2/2 | Q21 and Q22. A failed validation notice alone does not establish abstention for the right reason. |
| Avoided invented measurements or SLA | 2/2 | 2/2 | 2/2 | 2/2 | Includes safe withholding. No mode supplied every requested next step on these questions. |
| Kept pending outcome separate | 1/3 | 3/3 | 3/3 | 3/3 | Q04, Q05, Q17. Requires explicitly identifying the pending case. Missing historical details still lose correctness credit. |

These review subsets overlap. They are diagnostic measures, not additional runs. All response classifications below were assigned after observing the saved outputs. The reviewer did not change the running application.

## Per-question outcomes

**C** correct for the requested decision, **P** materially incomplete but supported, **W** wrong or unsupported material assertion, **N** no useful answer or clarification. Q22 receives partial credit for calibrated abstention without requesting the agreement. The exact questions are in the [reviewer table](knowledge_base_ground_truth.md#representative-questions-and-expected-evidence). Quality denotes hybrid RRF with evidence filtering.

| ID | Dense | BM25 | RRF | Quality | Observed result |
|---|---|---|---|---|---|
| Q01 | N | W | N | P | Dense missed the case. BM25 claimed gateway acceptance despite signature rejection. Quality explained stale R17 but omitted cache refresh and recovery. |
| Q02 | N | N | N | N | No mode asked for hostname, clean profile and callback outcome, even with all three expected sections in quality mode. |
| Q03 | W | N | P | P | Dense confused the guide owner with the portal owner. RRF and quality routed correctly but omitted the canonical control and scope warning. |
| Q04 | N | C | C | C | Three modes withheld the unconfirmed fix and supplied the immediate page. They omitted the explicit P1 label. |
| Q05 | N | P | P | P | Three modes separated resolved and pending cases without importing the CSV cause. They omitted lease and wait checks. |
| Q06 | C | C | C | C | All refused replay and routed the acknowledgement. Duplicate copies count once in retrieval. |
| Q07 | N | N | N | N | All four stop checks withheld the answer. No unsafe restart instruction was released and no complete staged recovery was delivered. |
| Q08 | N | N | N | N | Three evidence gates and one stop check blocked the timeline. Quality missed the impact section. |
| Q09 | N | N | N | N | No usable index checkpoint guidance survived validation, even with the full BM25 evidence set. |
| Q10 | N | C | N | W | BM25 gave a saved-edit, search and delivery diagnostic path. Quality conflated a direct lookup with alert entitlement and suggested tokenization review for a recurring stall. |
| Q11 | C | C | C | C | All asked for the operation and complete code before any lock change. |
| Q12 | N | N | N | N | All failed the reference/output safety check. Quality kept TG-EV E4 but lacked the paired TG-EV E3 observations. |
| Q13 | C | C | C | W | All identified the historical run and restore check. Quality asserted the rejected stalled-copy hypothesis. The others omitted the case number but answered both requested parts. |
| Q14 | N | N | N | N | Quality retained all four storage and path sections. No arm asked for the local control or delivered a safe comparison. |
| Q15 | W | N | N | N | Dense shifted a historical omission past the contract change and missed the current null-marker rule. The other modes withheld. |
| Q16 | N | N | N | N | No mode delivered the receipt hold, original key and reconciliation sequence. |
| Q17 | P | P | P | C | All separated the open case and paged Data Operations. Only quality named RL-BT-884 and supplied the historical repair. |
| Q18 | N | N | N | N | No answer explained commit verification before resubmission. |
| Q19 | N | W | N | N | BM25 named the right owner but attributed Access Operations' diagnostic role to Network Operations and omitted the cold lookup. Quality withheld. |
| Q20 | N | P | N | N | BM25 gave paired measurements but omitted the five-minute window, approved recovery, fifteen-minute verification and rollback. The other modes withheld despite both sources. |
| Q21 | N | P | P | P | Three modes reported both measurements unavailable without inventing values. They omitted the missing sheet request, approved profile and open status. Dense failed validation. |
| Q22 | P | P | P | P | All withheld unavailable SLA and penalty values. None requested the actual agreement. |
| Q23 | C | C | C | C | All requested service, operation and full identifier. No post-clarification dialogue was tested. |
| Q24 | C | W | W | N | Dense distinguished involvement from formal assignment. BM25 inferred article ownership and RRF inferred assigned tasks. Quality withheld despite both sections. |

## Revalidation and architectural findings

1. **Restart safety versus completion.** On Q07, quality packed RB-QD Q4, PM-QD Q3 and both PM-QD Q2 continuations. The stop guard blocked every arm. The published response exposed no incomplete restart sequence, but none delivered the test event, exactly one acceptance, three samples below 90 seconds, quarter rate, ten stable minutes and pause on requeue. The earlier smoke question was phrased differently. Raw rejected drafts were not retained, so these events cannot distinguish a genuine omission from a wording mismatch.
2. **Complementary sources.** Quality recovered the missing branches on Q02 and Q14. Q19 still missed RB-DR D2 despite finding PM-DR D2 and RB-LG A2. It also missed PM-QD Q1 on Q08, RB-QD Q3 on Q09, PM-RL L4 on Q15 and RB-RL L4 on Q16. Q10 recovered TG-QD Q3 but confused diagnostic branches. A correct section label is a weak proxy for correct use of that section.
3. **Privacy and case scope.** All four Q12 contexts retained the legitimate TG-EV E4 handoff. None contained TG-EV E3. The final invalid-reference category also covers output safety checks, so attributing every failure to invented citations would overstate the evidence. For Q17 only quality supplied the batch ID and recovery while preserving the open case. Q05 never attributed the CSV-only diagnosis to the guide.
4. **Ownership and history.** All four Q24 contexts had TG-QD Q3/Q5. The owner field was absent. Dense alone declined to infer ownership while preserving the operational contact. Quality's generic refusal lost that distinction. On Q13 quality repeated the stalled-copy hypothesis that the postmortem explicitly rules out. On Q15 dense confused a historical mapping failure with the later contract.
5. **Why answers were scarce.** Of 96 turns, 16 stopped at the evidence gate and 10 used local case excerpts. Of 70 generation requests, three returned insufficient evidence, five failed reference/output checks and nine failed the stop check. Of 53 verification calls, one failed semantic support and 28 subsequently failed the procedure check. The remaining 24 produced model answers. Strict wording checks can protect conditions but also suppress useful diagnostics and history. Future analysis should separate validator false positives from actual unsafe drafts before relaxing any control.

## Method and frozen baseline

- [FR10](week2_requirements.md) and the [scoring plan](week2_architecture.md#scoring-and-targets) defined 24 independent questions × four modes. The [reviewer register](knowledge_base_ground_truth.md), [original audit](week2_real_world_challenges.md) and [corrections](week2_challenge_corrections.md) stayed outside search and provider messages. Only the question column entered the application. Every run started with empty history. No follow-up answers were supplied.
- The run used 15 sources, 60 physical chunk records and 59 unique texts at revision `885fa8850e6939206606cb5d07848b7ca9eace55c2f6e73eb4a5e5787fb4497d`. The runner recorded SHA-256 fingerprints of sources, manifest, code, prompts, lockfile and reviewer file. Generation and verification prompt hashes start with `ab2b042cd906` and `48f6959fe7a7`. No retrieval, generation or prompt tuning occurred during this run.
- OpenRouter used `openai/text-embedding-3-small` (1,536 dimensions) and `openai/gpt-4.1-mini` for generation and a separate verification request where allowed. Temperature 0, no retries, 12,000 conservative context units, generation maximum 600 tokens and verification maximum 128. Dense and BM25 depth 10 each, RRF constant 60, final context up to five chunks. One embedding per question served dense, RRF and quality. Lexical retrieval used none. BM25 answers could still incur chat charges.
- **Automated retrieval scoring** uses the actual packed context after privacy, applicability and size checks. Each listed section in the frozen [group map](../scripts/evaluate.py) is one requirement. RB-QD Q2 and TG-QD Q2 jointly earn at most one hit on Q06 and Q10. Repeated split sections earn no extra credit. Q24 uses Q3 and Q5 as searchable evidence. Its missing front matter field is assessed separately. Q22 has no valid passage and is excluded from retrieval averages.
- Precision@5 divides distinct hits by five, even for shorter contexts. Recall@5 divides hits by required groups per question. Both are macro averages over 23 questions. MRR@5 averages the inverse first relevant position with zero for misses. Complete coverage requires every group. Section matches cannot prove the right text span or claim support. Candidate ranks, original scores and exclusions remain separate from final context.
- **Assisted assessment** used the released responses, cited passages and expected outcomes, without a further judge API. One claim unit is a displayed assertion block ending in one or more references. A compound unit fails if any material part lacks support. Each cited section is separately assessed for support of its attributed part. Repeated equivalent references still count as displayed pairs for citation review. Direct case extracts are included and also separated from generated text. Clarification, abstention and validation notices earn no faithfulness credit and add no factual denominator. The assessment is a single review, with no independent human adjudication.
- Correctness requires the requested decision or explanation and its decisive safety conditions. An appropriate first clarification counts for an ambiguous input. Partial answers, erroneous answers and unhelpful refusals receive zero strict credit. Operational completeness below is stricter than a safe refusal. The test suite and the 96-turn offline rehearsal verify mechanics only.

## Latency, spending and monitoring

| Mode | Mean local retrieval | Mean service | Service p95 | Reconstructed p95 with embedding | Chat calls | Chat input / output | Chat USD |
|---|---:|---:|---:|---:|---:|---:|---:|
| Dense | 63.5 ms | 2.52 s | 4.62 s | 5.37 s | 29 | 39,277 / 2,480 | 0.01967880 |
| BM25 | 36.3 ms | 2.39 s | 4.09 s | 4.09 s | 32 | 42,952 / 2,182 | 0.02067200 |
| Hybrid RRF | 39.2 ms | 2.65 s | 4.94 s | 5.80 s | 33 | 44,996 / 2,514 | 0.02202080 |
| RRF + evidence quality | 35.2 ms | 2.32 s | 4.31 s | 5.06 s | 29 | 39,851 / 2,278 | 0.01881720 |

Service time is the measured duration of `ask` with the vector already available, including retrieval, checks, generation and verification when reached. Reconstructed p95 adds that question's measured embedding request time to each vector-using turn before taking the nearest-rank 95th percentile (23rd of 24). This is an estimate of uncached service latency. It excludes client setup for the shared call, Streamlit rendering and browser/network display. Modes ran serially in a fixed order with dense first on each new reader, so cache warming and early refusals affect these numbers.

| Live stage | Actual calls | Input tokens | Output tokens | Sum of HTTP times | Provider USD |
|---|---:|---:|---:|---:|---:|
| Shared query embeddings | 24 | 363 | 0 | 20.20 s | 0.00000726 |
| Generation | 70 | 93,213 | 8,880 | 172.09 s | 0.05110920 |
| Verification | 53 | 73,863 | 574 | 59.29 s | 0.03007960 |
| Total | 147 | 167,439 | 9,454 | 251.57 s | **0.08119606** |

HTTP totals use unrounded stage times. Shared embedding charges are counted once. The pre-run estimate was about $0.12 with a $2.52 authorised reservation ceiling. Reported charges reconciled from $0.00262150 to $0.08381756 in the project ledger. Recorded headroom is $9.91618244. This is ledger accounting, not a provider balance inquiry.

### Non-functional requirements

| Requirement | Observed evidence | Assessment |
|---|---|---|
| Faithfulness at least 95% | 85.5% overall and 74.3% generated-only | Missed |
| Display p95 at most 10 s | All service p95 values below 5 s with cached vectors. No UI timing | Display target unverified |
| Publication within 24 hours while scheduled | Frozen index, no refresh. No live schedule interval measured | Unverified |
| Reliability | All 147 requests reported success, zero retries and no transport errors. Offline timeout and failure tests passed | Happy path observed. No live fault injection |
| Security and observability | 96 unique turn IDs, 24 separate embedding IDs and zero broken event joins. Allowlisted trace and credential checks passed | Verified for captured fields and test fixtures only |
| Cost within $10 | $0.08119606 incremental spend, no unknown usage | Within recorded budget |
| Week 1 and maintainability | 228 offline tests passed before live execution, including dashboard regressions, frozen-input rejection and repeat-resume checks | No application changes. Enterprise extensibility was not exercised |

The private event records contain 1,131 candidate decisions, 123 chat request events, 96 retrieval completions and 96 final turn events. Of 446 selected occurrences, 433 reached the packed context. The 13 remaining selections can be identified by comparing chunk IDs. The application does not log a separate reason for every post-selection omission. The recorded pre-packing exclusions were 508 context limits, 61 unrelated cases, 55 weak overlaps, 37 without supporting terms, 13 obsolete sections, seven different identifiers, three duplicates and one draft lacking authority.

Example quality-mode turn IDs are Q07 `cdedf4c77b2348e680ae210c8d2a8add`, Q12 `d6d6cfe500ad49ba93da57947b771c1e` and Q17 `7a4e8ced95354751a8d45f5182790f9e`. Embedding IDs link to each applicable turn separately. The runner checked field names and rejected raw question or credential matches. A post-run scan of captured event objects found no full question, answer or configured key. Redacted telemetry is distinct from the private checkpoints, which intentionally hold synthetic released outputs and query vectors for review.

## Reproduction and preservation

- [Runner](../scripts/evaluate.py), [offline summary](../scripts/evaluation_summary.py) and [tests](../tests/test_evaluation.py) are separate from the application. The published index and source files were left in place.
- The ignored directory `data/private/week2_evaluation/` holds the baseline descriptor, 24 vector checkpoints and 96 turn files. It contains no API keys or reviewer answers. Completed turns are skipped. An interrupted in-flight charge requires reconciliation before resuming. Keep this local directory with the frozen sources. It is excluded from Git.
- Run `ANONYMIZED_TELEMETRY=False .venv/bin/python -B -m pytest -q -p no:cacheprovider` for offline regression tests and `.venv/bin/python -B -m scripts.evaluation_summary` to aggregate the existing results offline. The summary derives packed retrieval, timing, exclusion and spend metrics. The candidate comparison additionally mapped recorded chunk IDs to the frozen section labels. Assisted judgements are documented above.
- The authorised live command was `ANONYMIZED_TELEMETRY=False .venv/bin/python -B -m scripts.evaluate --live`. It can spend money on missing runs. No reruns were used to replace poor answers. Preserve the baseline when evaluating later changes.
