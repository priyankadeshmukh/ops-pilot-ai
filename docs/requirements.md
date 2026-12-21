# OpsPilot AI requirements

OpsPilot AI will help IT operations teams identify recurring failures, compare
service reliability and understand the unresolved backlog. Analysts should be
able to trace each finding to the incident records behind it.

## Implementation status

The local dashboard implements FR1–FR5 for analytics. The AI evidence
portion of FR3 and the analytics-specific AI features in FR6–FR9 remain
unimplemented. [Week 2 chat](week2_requirements.md) uses synthetic Markdown
only. Its usage tracking applies to document questions. No dashboard rows,
aggregate metrics or filters feed that chat. The tables retain the original
Week 1 targets for comparison.

## Week 1 functional requirements

| ID | Planned behaviour |
| --- | --- |
| FR1 | Load the synthetic CSV by default or accept an uploaded incident CSV. Validate both and report errors by row and field. |
| FR2 | Show total, Open, In Progress, Resolved, unresolved and P1 counts, plus mean time to resolution (MTTR) in hours. |
| FR3 | Filter by UTC creation date, severity, service, status and assigned team. Apply the same filters to all views and AI evidence. |
| FR4 | Chart daily incident counts and severity distribution. Highlight recurring issues by service and title. |
| FR5 | Let users select an incident and inspect its individual fields locally. |
| FR6 | Generate plain-language AI summaries, insights and recommendations grounded in supplied analytics. Cite supporting metrics or incident IDs where available. |
| FR7 | Support conversational questions and follow-ups about supplied analytics. State when the available evidence is insufficient. |
| FR8 | Track LLM input and output token usage, response latency and errors. |
| FR9 (optional) | Allow the LLM to request one read-only analytics function with validated arguments. |

## Week 1 non-functional requirements

| Quality | Requirement |
| --- | --- |
| Security | Keep credentials in environment variables. Limit incident data sent to the LLM to approved aggregate metrics and necessary non-sensitive evidence IDs. Exclude secrets and incident content from logs. |
| Accuracy | Calculate metrics deterministically. Check AI claims against supplied evidence and distinguish recommendations from observed facts. |
| Reliability | Reject invalid input with actionable errors. Keep filters, results and record exploration available without a working LLM. |
| Maintainability | Separate ingestion, analytics, UI, prompts, response models and provider code as described in the [architecture](architecture.md). |
| Extensibility | Keep analytics independent of the LLM provider so later features can reuse the same calculations. |
| Cost efficiency | Request AI output only on demand. Bound conversation history and send only relevant evidence. |
| Testability | Use pytest to verify validation, metrics and AI behaviour offline with mocked provider responses. |

## Default synthetic dataset

Use Python 3.11 and the existing uv project. Run
`uv run scripts/generate_data.py` from the project root to regenerate
`data/incidents.csv`. The script replaces that sample file using only the
standard library and seed `20261213`. All services and incidents are fictional.

The UTF-8 CSV must contain 200 incidents created September 15 through
December 13, 2026 inclusive, covering all 90 UTC dates. Each row represents
one incident as of the end of December 13. Timestamps use ISO 8601 with a
UTC `Z` suffix.

The snapshot contains 160 Resolved, 25 In Progress and 15 Open incidents.
The 40 unresolved incidents include 2 P1, 7 P2, 18 P3 and 13 P4 cases.
Of these, 34 were reported in the final 14 UTC days (November 30 through
December 13). The other six are 15 to 60 days old for backlog analysis.

## CSV validation

Apply the field rules below to the default file and uploads. The fixed dates,
counts, severity mix and fictional services above describe only the synthetic
sample. Use trusted synthetic data only in this prototype.
CSV validation cannot determine whether data is confidential.

The default snapshot is December 13, 2026. Uploads require a caller-supplied
snapshot date. Both creation and resolution must precede midnight UTC at
the start of the following day.

| Fields | Rules |
| --- | --- |
| `incident_id` | Unique, nonempty identifier |
| `title`, `description` | Recurring symptom and reported impact |
| `service`, `category`, `assigned_team` | Service, issue type and responsible team |
| `severity` | P1 (critical), P2 (high), P3 (moderate) or P4 (low) |
| `status` | Open, In Progress or Resolved |
| `created_at`, `resolved_at` | Creation is required. Resolution must follow creation and fall within the snapshot for resolved rows. Otherwise leave it blank. |
| `root_cause`, `resolution_notes` | Record cause and fix for resolved incidents. Leave notes blank for unresolved incidents. The cause may be unknown. |

Backlog equals Open plus In Progress for the selected incidents at the dataset
snapshot. Filtering by creation date cannot reconstruct past backlog levels.
