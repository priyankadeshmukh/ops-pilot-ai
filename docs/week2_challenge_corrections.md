# Week 2 audit corrections

20 December 2026 · Offline follow-up to the [original challenge audit](week2_real_world_challenges.md)

The original audit remains the pre-fix record. This follow-up covers four corrections. The full suite passed **226 tests** in 5.43 seconds, including 29 new cases. No live calls or production refresh were performed.

## Corrections and regression evidence

| Gap | Implementation | Offline result |
|---|---|---|
| Reversed or incomplete procedures | [Answer validation](../src/troubleshooting.py) compares complete conditional sentences, including trigger and action. Operational wording must match the claim's own approved evidence. Full procedures must retain recognised mandatory conditions. A limited passive form is accepted for a conditional follow-up. Reference membership and the model verdict remain separate. | `test_operational_release` rejected ten altered or incomplete drafts, including “Never pause”, a reversed trigger, changed numbers, missing acknowledgement, approval and rollback. The unchanged procedure passed. The verifier double always returned approval when reached. |
| Incident prose misclassified as CSV | [Incident record checks](../src/retrieval.py) examine individual fields and lines before JSON serialization. A narrow inline region/status sentence is allowed only in public synthetic passage text. User queries, history and output retain stricter checks. Dashboard uploads remain outside chat. | `test_csv_before_embedding`, `test_csv_passage` and `test_prose_handoff` blocked pasted rows, quoted fields, headers and unsafe history. Q12 kept TG-EV E4 alongside both sources' E3/E4. |
| Missing complementary evidence | [Quality selection](../src/retrieval.py) follows symptom and worksheet adjacency, explicit references, shared identifiers, dependency names and single-case report membership within the pinned, filtered records. Added passages outside the shortlist carry zero RRF score and no channel ranks. Original channel searches are unchanged. Drafts supply observations only. | `test_symptom_evidence` and `test_companions_obey_filters` exercised symptom wording, case comparisons, timelines and filter isolation. Q02 gained TG-LG B2 and RB-LG A2. Q14 gained TG-DR D1/D2 and RB-EV E2. Q19 gained RB-DR D2 and RB-LG A2. All three now contain the requested evidence groups. |
| Mixed resolved and pending incidents | [Case handling](../src/troubleshooting.py) uses explicit case/status pairs and separately attributed excerpts. Only a single-case final report can supply additional historical paragraphs. A pending case can carry an adjacent immediate escalation from an approved runbook. Conflicting status blocks attribution. | `test_separate_case_outcomes`, `test_case_conflict` and `test_mixed_guide_sentences` verified case isolation, escalation and exclusion of unrelated repairs and hypotheses. Q04 retained immediate escalation. Q05 reported the historical repair without assigning a cause to the pending case. Q17 reported batch RL-BT-884 under INC-2026-0019 and kept INC-2026-0200 open with immediate paging. |

Regression files are [test_retrieval.py](../tests/test_retrieval.py) and [test_troubleshooting.py](../tests/test_troubleshooting.py). The case answers are deterministic extracts from screened context, with no chat generation or model verification call. In normal quality mode the query embedding still precedes this decision.

## Replay of all 24 questions

The suite ran with `ANONYMIZED_TELEMETRY=False .venv/bin/python -B -m pytest -q -p no:cacheprovider`. For the separate replay, a temporary index used the test suite's deterministic token-hash embeddings, real local ChromaDB and BM25, 60 records and 59 unique texts. Each [question](knowledge_base_ground_truth.md) ran independently in default quality mode with no conversation history. Only the question column entered the pipeline. The replay checked that the packed chunk IDs matched retrieval in order, no turn errored, and each turn contained at most five chunks.

**17 draft boundaries, 3 local answers, 2 clarifications and 2 insufficient-evidence responses.** The prior audit recorded 18 draft boundaries, 2 clarifications and 4 insufficient responses. A draft boundary means the run reached a stubbed chat adapter. No model answer was generated or evaluated there. Repeated section labels denote separate chunks.

| Question | Packed references in order | Decision |
|---|---|---|
| Q01 | PM-LG A1, PM-LG A2, PM-LG A4, PM-LG A3, TG-LG B3 | draft |
| Q02 | RB-LG A1, PM-LG A2, TG-LG B1, RB-LG A2, TG-LG B2 | draft |
| Q03 | TG-LG B2, TG-QD Q3, PM-LG A3, PM-DR D2, TG-LG B1 | draft |
| Q04 | RB-LG A1, TG-LG B3, RB-LG A2 | local answer |
| Q05 | TG-LG B3 | local answer |
| Q06 | RB-QD Q2, PM-QD Q2, RB-QD Q1, PM-QD Q2, RB-QD Q3 | draft |
| Q07 | RB-QD Q4, PM-QD Q3, PM-QD Q2, PM-QD Q2, PM-DR D3 | draft |
| Q08 | PM-QD Q2, PM-QD Q2, PM-QD Q3, PM-QD Q1, RB-QD Q4 | draft |
| Q09 | TG-QD Q3, TG-QD Q1, RB-QD Q4, PM-QD Q2, RB-QD Q2 | draft |
| Q10 | RB-QD Q1, TG-QD Q1, RB-QD Q2, RB-QD Q4, PM-QD Q1 | draft |
| Q11 | RB-EV E2, TG-EV E1, PM-EV E3 | clarify |
| Q12 | RB-EV E1, TG-EV E4, RB-EV E3, RB-EV E4, TG-EV E3 | draft |
| Q13 | PM-EV E2, PM-EV E4, PM-EV E3, PM-EV E1, PM-RL L3 | draft |
| Q14 | RB-EV E1, TG-DR D1, TG-EV E2, TG-DR D2, RB-EV E2 | draft |
| Q15 | RB-RL L2, TG-RL L2, PM-RL L1, PM-RL L2 | draft |
| Q16 | RB-RL L2, PM-RL L2, PM-RL L4, RB-RL L3, PM-DR D3 | draft |
| Q17 | PM-RL L1, RB-RL L4, RB-RL L1, PM-RL L3, PM-RL L2 | local answer |
| Q18 | RB-RL L5, PM-RL L2, RB-RL L2 | draft |
| Q19 | PM-DR D2, PM-DR D3, RB-LG A3, RB-DR D2, RB-LG A2 | draft |
| Q20 | TG-EV E2, TG-DR D1, RB-DR D3, TG-DR D2, RB-EV E3 | draft |
| Q21 | TG-DR D3, TG-DR D2, RB-DR D1, RB-DR D3, TG-DR D1 | draft |
| Q22 | PM-DR D1, RB-LG A1 | insufficient |
| Q23 | None | clarify |
| Q24 | TG-QD Q5, TG-QD Q3 | insufficient |

## Remaining limitations

- Exact operational wording can reject safe paraphrases. Conditional matching and mandatory sentence recognition are bounded language rules. They do not prove general semantic consistency. No live verifier or provider ranking was evaluated.
- The incident safeguard targets the project schema. It may reject unfamiliar narrative formats. It cannot identify every possible encoding of sensitive information. Only authorised synthetic data belongs in chat.
- Some unrelated passages remain. Q09 lacks the contrasting RB-QD Q3, Q10 lacks TG-QD Q3, Q15 lacks PM-RL L4 and Q16 lacks RB-RL L4. Q23 asks for clarification without retrieving supporting passages. Q21 still requires answer-level review for the missing measurements. Q24 still abstains instead of explaining unknown ownership versus routing.
- The case extractor recognises explicit status wording and bounded excerpts. It can omit detail, such as the next diagnostic checks for Q05. It cannot reconstruct an outcome from missing records. The offline replay does not establish end-to-end accuracy or results across all four modes.
