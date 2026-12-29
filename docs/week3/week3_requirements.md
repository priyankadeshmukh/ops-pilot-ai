# Week 3 requirements and delivery status

OpsPilot investigates **authorised synthetic incidents only**. The caller gets
structured evidence to review independently. Nothing in this prototype changes
an incident, contacts an on-call team or executes a remediation.

| Requirement | Final status | Boundary |
| --- | --- | --- |
| Reuse the validated incident dataset | Implemented in Step 4 | Bundled sample only. No upload, arbitrary path or dashboard filters. |
| Provide four typed, read-only tools | Implemented in Step 4 | [Contracts and limits](week3_tools.md) distinguish empty results from failures. |
| Support native GPT-4.1-mini tool selection | Verified on live examples | Native lookup, analytics and knowledge search succeeded. Historical similarity was exercised offline. |
| Finish through native control | Verified live | [finish_investigation](week3_tools.md#terminal-control) validates a disposition and ends locally. The first two assistant-text attempts failed. |
| Let the model decide whether to continue | Implemented | [StateGraph](week3_architecture.md) routes validated decisions without a fixed tool order. |
| Preserve provenance and distinguish evidence types | Implemented | Local findings retain tool IDs and references. Similar symptoms cannot establish causality. |
| Bound cost and execution | Implemented | Host limits, conservative token accounting and shared local USD ledger. Deadline checks cannot preempt every blocking operation. |
| Protect sensitive content | Implemented safeguards | Consent defaults off. Screening is heuristic. No raw CSV uploads, keys, reviewer answers or unrestricted model narrative belong in requests. |
| Restrict tool selection | Implemented, boundary tested offline | Only the terminal control is advertised on the final decision or when no executions remain. |
| Preserve investigation state | SQLite, live clarification and review | [Checkpoint and resume](week3_architecture.md#sqlite-checkpointing-and-clarification) require an isolated thread, single-use capability and renewed consent. |
| Present operational conclusions | Restricted | No generated instructions or diagnosis. The model can recommend human review only. |
| Human escalation decision | Live approval, offline rejection and replay tests | [Host-only approval](week3_security.md) binds a one-time decision to a persisted proposal. Only approval can create a simulated local ticket. |
| Local investigation trace | Verified offline and in saved live traces | Expose only `result["trace"]` for activity display. [Security boundaries](week3_security.md) cover telemetry, local storage and residual risks. |
| Incident Investigation tab | Offline integration tests and targeted live retests | [User instructions](../../README.md#investigate-a-synthetic-incident) cover consent, isolated starts, clarification, source references, review, trace and session reset. |

## Verification record

The [evaluation history](week3_evaluation_and_learnings.md) separates all
11 documented live attempts from offline tests. The final two runs confirmed
clarification with resume and combined analytics with fresh citations.

| Stage | Offline results | Scope |
| --- | --- | --- |
| Step 4 | 24 new tests, 389 total passed | Tool schemas, synthetic lookup, search, analytics, permissions, revision checks and offline hybrid retrieval. SQLite saver initialisation checked separately in memory. |
| Step 5 | 31 new cases, 420 total passed | Native request and result pairing, dynamic selection, privacy, outcomes, failures, retries, limits and prior regression suites. |
| Step 5 diagnostic follow-up | 19 new cases, 439 total passed | [Final-response diagnostics](week3_architecture.md#final-response-diagnostics), redaction, clarification rules, evidence identity and retention after failed decisions. Offline only. |
| Step 5 native finish | 452 total passed, including 63 investigation cases | Native control routing, bounded two-request lookup, evidence checks, dispositions, malformed calls and refusal of assistant text. |
| Step 6 | 16 new cases, 468 total passed | [SQLite and menu tests](../../tests/test_investigation_store.py) cover a separate writer process exiting before resume, restored history and limits, simultaneous claims, isolation, privacy and checkpoint failures. |
| Step 7 | 18 new cases, 486 total passed | [Escalation tests](../../tests/test_escalation.py) cover restart, explicit approval, rejection, tampering, cross-thread access, simultaneous decisions, replay and storage failures. |
| Step 8 | 505 total passed | [20 trace and guardrail cases](../../tests/test_investigation_trace.py) cover escalation intent, provenance, privacy, retries, settlement, restart, scan expiry, revision changes and storage isolation. Earlier escalation tests now enforce the explicit-request policy. |
| Step 9 | 512 total passed | [Seven Streamlit tests](../../tests/test_investigation_ui.py) exercise mocked host responses, reruns, consent, isolation, findings, approval, rejection and failures. The loopback server health check returned HTTP 200. No live provider calls. |
| Final clarification correction | 524 total passed | [12 additional cases](../../tests/test_incident_clarification.py) cover ID provenance, clarification, empty lookups, comparisons, aggregate requests and missing scan metadata. |

Run `.venv/bin/python -m pytest -q` from the project root. The Step 5
[tests](../../tests/test_investigation.py) use scripted HTTP responses and
temporary storage. Passing these tests gives no live accuracy, latency or cost
measurement. [Week 2 evaluation results](../week2_frozen_mini_evaluation.md)
belong to a different workflow.

## Remaining limits

Broader evaluation of diagnostic relevance and safe recommendations remains
open. No model-accessible write tool is authorised. Checkpoint retention,
recovery after losing a session and authenticated reviewer identities remain
outside the prototype.
