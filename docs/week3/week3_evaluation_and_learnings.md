# Week 3 evaluation and learnings

**29 December 2026 · Both final live retests completed.** The clarification
path resumed the same investigation and returned **Resolved**. The combined
path counted **29 Ember Vault incidents** and returned **four approved RB-EV
sections** with verified scan freshness. Together they cost **$0.00289768**.

These targeted checks demonstrate evidence collection, state transitions and
source checks. A completed investigation is a validated disposition. It gives
no general measure of diagnostic accuracy, claim support, recommendation
safety or operational completeness. No remediation was executed.

## Live evaluation history

Runs 1–3 use the [original smoke-test records](week3_prompts.md#live-smoke-test).
Their times are end-to-end graph seconds. Runs 4–11 use one final checkpoint
per thread, including cumulative attempts across resumes. Times for 4–9 are
checkpointed active seconds rounded to milliseconds, excluding human wait and
final display overhead. Runs 10–11 use the operator's reported active times,
consistent with the stored traces. No time measures browser rendering.

| Run | Scenario and observed outcome | Model / embedding calls | Seconds | Reported USD |
| --- | --- | ---: | ---: | ---: |
| 1 | Lookup returned Resolved. Final response rejected with `invalid_response`. | 2 / 0 | 6.26518 | 0.00103360 |
| 2 | Lookup retained. Revised assistant-text contract failed with `final_json_invalid`. | 2 / 0 | 4.56186 | 0.00101360 |
| 3 | Native finish available. A second investigation tool was requested beyond the cap and blocked before execution. | 2 / 0 | 5.51558 | 0.00104160 |
| 4 | Direct lookup completed with Resolved and a validated native finish. | 2 / 0 | 4.975 | 0.00100240 |
| 5 | Ember Vault analytics completed with 29 incidents. | 2 / 0 | 3.964 | 0.00111000 |
| 6 | Analytics returned 29. An empty knowledge search and a mixed-service search ended in `knowledge_unverified`. | 4 / 2 | 9.579 | 0.00260910 |
| 7 | Analytics returned 29 and RB-EV E1–E4 were approved. Unknown freshness blocked completion. | 3 / 1 | 7.008 | 0.00208688 |
| 8 | Open incident lookup, review interrupt and host approval created one simulated ticket locally. | 2 / 0 | 3.711 | 0.00100280 |
| 9 | Ambiguous status request produced five empty guessed lookups and insufficient evidence. | 6 / 0 | 11.006 | 0.00223600 |
| 10 | Clarification before any request. Resumed with INC-2026-0001, confirmed Resolved and completed. | 2 / 0 | 4.31 | 0.00106720 |
| 11 | Analytics and retrieval completed with 29 incidents, RB-EV E1–E4 and fresh scan metadata. | 3 / 1 | 7.20 | 0.00183048 |

The 11 documented runs used 30 model and four embedding requests, costing
**$0.01603366** in reported charges. This includes failures and excludes
unrelated ledger activity. The tests span different contracts and budgets.
They are unsuitable for an aggregate accuracy rate or latency benchmark.

## Protocol corrections

The first failure's precise cause remains unknown because the original
diagnostic combined several checks. Stage-specific codes pinpointed strict
JSON decoding in the repeat. The rejected payload was not retained. Offline
fixtures also exposed inconsistent clarification fields. The final adapter
uses a native `finish_investigation` schema with a mandatory target only for
clarification. It accepts no assistant prose as a final decision.

Run 3 exposed a menu that still advertised investigation tools after the
execution budget was spent. The host now advertises only the terminal control
in the last decision slot or when no tool executions remain. Independent
execution limits remain in place. Later traces confirm native completion.
The exact restricted-menu boundary and attempts to bypass it were tested offline.

## Verification boundary

The [offline suite](week3_requirements.md#verification-record) passed 524 tests
in 24.10 seconds on the final review. Mocked providers cover malformed calls,
similarity search, exhausted budgets, expiration of scan freshness, rejection,
approval replay, tampering, storage faults and reruns. Live traces demonstrate
specific lookup, analytics, knowledge, clarification and approval paths.
They do not cover every tool, fault or form of ambiguous user intent.
See [demo inputs and expected observations](../../README.md#investigate-a-synthetic-incident).

## Incident identity and clarification

The live question “What is the status of the incident?” produced five empty
lookups and an insufficient-evidence outcome. The original graph checked the
format of the ID and blocked duplicate requests. Five distinct invented IDs
could still pass because the graph did not check where each ID came from.

The [graph](../../src/investigation.py) now pauses locally for clear single-incident
status requests missing an ID. It checks proposed IDs against user turns or
matching structured records from relevant historical searches. Unsupported
lookups trigger clarification before dispatch. An empty lookup stops further
guesses while allowing checks of other explicitly requested IDs. Continuation
uses the same thread, a single-use capability and renewed consent.

[Offline regression tests](../../tests/test_incident_clarification.py) confirmed
zero provider requests and zero lookups before clarification for the reported
question. The full suite passed 524 tests after that correction. Run 10 subsequently confirmed the corrected flow live.

## Approved RB-EV evidence and unknown freshness

Two saved investigations ended with `knowledge_unverified`. In the clearest
case, RB-EV E1–E4 were all approved and retrieval returned no warning flags.
The other run included multiple services and draft material. Both successful
knowledge results recorded unknown scan time and unknown freshness.

The published manifest was present, but `data/private/knowledge_index/scan.json`
was absent before maintenance. [Week 2 freshness checks](../../src/knowledge_index.py)
require a successful scan tied to the active revision. The graph requires
`stale` to be explicitly false. Approval describes the source's authority.
It cannot establish when the index was last checked. The original reason for
the missing scan record remains unknown.

An offline reproduction removed the scan record from a temporary index.
The approved evidence was withheld. An unchanged refresh restored freshness
and the mocked investigation completed on the same revision. The validation
rule and Week 2 retrieval code were left intact.

## Controlled local refresh · 29 December 2026

A preflight on a temporary index copy confirmed zero pending embeddings and
no publication. The existing Week 2 `KnowledgeIndex.refresh()` then ran on
the local index with retries disabled, network access blocked in the refresh
process and a stop before dispatch for any nonempty embedding batch.
The normal refresh wrote the scan record. A new index reader verified the
revision, scan time, stored evidence and BM25 alignment.

| Check | Observed result |
| --- | --- |
| Sources | All 15 Markdown SHA-256 hashes matched the manifest and remained unchanged. No additions, changes or deletions. |
| Scan health | Missing before refresh. New successful scan at 2026-12-29 17:38:49.754775 UTC, within the measured refresh interval. The active revision matched and `stale=false`. |
| Publication | `published=false`. Manifest bytes and original publication time of 2026-12-20 11:03:28.686025 UTC unchanged. No new publication lag was recorded. |
| Index consistency | 60 Chroma records, 60 BM25 records, matching IDs and verified metadata. 59 distinct texts and 59 distinct 1,536-dimensional vectors. |
| Expenditure | Zero new embeddings, provider requests and tokens. US$0.00 incurred. Spending ledger byte-for-byte unchanged. |
| Week 3 persistence | SQLite integrity checks passed before and after. Database and sidecar hashes matched. Six threads, 51 checkpoints, 446 checkpoint write rows, one simulated ticket and one escalation history row remained intact. |

Unchanged index revision
`885fa8850e6939206606cb5d07848b7ca9eace55c2f6e73eb4a5e5787fb4497d`.

Refresh correlation ID `26e5545d62b449daa6d3bff54bac7993`.

A successful scan can restore freshness independently of publication.
Use the [normal refresh procedure](../week2_ingestion.md) when scan health
is unknown or stale. Future changes may require paid embeddings. The scan
ages after 24 hours. Historical checkpoints retain their original findings.
The refresh itself made no provider calls. Run 11 subsequently verified a fresh lookup live.
