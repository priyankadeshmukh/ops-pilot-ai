# Week 2 · Evidence excerpts and answer validation

The [previous diagnostic replay](week2_validation_diagnostics.md) and earlier evaluations are unchanged. This cycle changed generation and validation only. Retrieval depth, models, budget, context and output limits stayed fixed.

## Design

| Decision | Rationale |
|---|---|
| Number body excerpts after packing. Each claim selects one span and one literal document and section reference. | A server lookup binds the exact source text, including when two chunks share a section label. Invented quotes, unknown numbers and mismatched references cannot supply evidence. Numbers are local to that turn. |
| Give the verifier each assertion, its exact excerpt and surrounding evidence. | This replaces nearest-sentence matching and the general ban on new vocabulary. The verifier assesses entailment, qualifiers, chronology, attribution and applicability. A valid pointer alone confers no support. |
| Separate historical facts, diagnostic observations and actions. | Facts can be paraphrased. Actions select whole current approved runbook instructions. The renderer quotes the selected source wording directly. Generated action wording never reaches the user. |
| Keep deterministic vetoes for observable conflicts and operational controls. | Check identifiers, quantities, units, direction, uncertainty, polarity, authority, step order, prerequisites, stops and rollback. Scope procedure coverage to selected source steps. A semantic pass cannot override a failed safeguard. |
| Require individual support and independence for partial release. | After any exclusion, remove actions and send only eligible claims for review. A partial answer may include only independently useful facts and a limitation. Never display a fragment of a rejected procedure. |
| Separate incident identity from row screening. | A narrative incident ID must occur in the selected excerpt. Delimited text must repeat a screened synthetic sentence exactly. Unknown identities and row-like output have separate rejection codes. Raw user input and history receive no prose exemption. |

The production path is in [troubleshooting.py](../src/troubleshooting.py) and [answer_checks.py](../src/answer_checks.py). The [diagnostic harness](../scripts/diagnose_validation.py) inspects span positions, categories and rule outcomes without saving rejected drafts. The [chat regressions](../tests/test_troubleshooting.py) and [diagnostic regressions](../tests/test_diagnose_validation.py) use synthetic providers. Existing fixtures were migrated to the new schema. Semantic support for novel vocabulary is now tested with a negative verifier verdict. The old lexical veto no longer serves as a second semantic judge.

## Verification

**306 offline tests passed.** All 24 cached-vector rehearsals packed the same chunk IDs as the frozen quality run. These checks establish behaviour under controlled inputs and unchanged retrieval, without measuring live answer quality.

**Approved live smoke test · 0/3 correct.** All three returned the same notice without citations.

> I couldn't verify the claims or required conditions. No change is recommended.

| Case | Observed validation path | Service time | USD |
|---|---|---:|---:|
| Q06 | Two draft claims. One failed atomicity screening. The remaining diagnosis pointed to RB-QD Q2 span 7, an instruction prohibiting replay. The role check returned `unverified_action`. No complete handoff was released. | 3.83 s | 0.0014396 |
| Q08 | Five draft claims. Atomicity screening failed and claims 3–5 failed reference validation. The remaining history claim pointed to RB-QD Q4 span 1, a current runbook instruction. The role check returned `unverified_action`. No timeline was released. | 7.75 s | 0.0021120 |
| Q12 | Twelve draft claims. Claim 2 triggered `incident_output` with an embedded incident identifier and a comma. The three remaining facts failed local polarity, quantity and instruction checks. No procedure was released. | 8.74 s | 0.0020228 |

Six successful chat calls used 9,220 input and 1,179 output tokens. The total was $0.0055744 against the $0.08 ceiling. No retries or new embeddings. Checkpoints containing only released responses and sanitised diagnostics are in the ignored directory `data/private/week2_excerpt_smoke/`.

Each verifier accepted the surviving subset for support. Screening had already removed part of each draft, so completeness was forced false. None of the remaining claims passed all local checks. The diagnostics cannot establish that every local rejection was semantically justified or that a privacy flag indicates an actual leak. No generated factual claims were released, so generated faithfulness is unmeasured.

## Limitations

The model must still select the correct role, source and span. A compound claim can fail before semantic review. A single selected excerpt may be too narrow for a fact that needs evidence across multiple passages. Procedure fragments are conservatively withheld when a continuation or multiple chunks of the same section are detected. Source selection and cross-section applicability still require semantic verification. No further tuning or 24-question live run followed this smoke test.
