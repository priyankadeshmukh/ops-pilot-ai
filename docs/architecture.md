# OpsPilot AI architecture

## Current data flow

`scripts/generate_data.py` writes `data/incidents.csv` offline. It first
samples backlog ages by status and severity. Unresolved P1 incidents are
at most five hours old and P2 incidents at most two days old. Older cases
are P3 or P4. These age ranges are synthetic assumptions.

The generator schedules resolved incidents on any missing UTC dates before
distributing the remainder across the full window. It samples recovery times
by severity, limiting each duration to the time left before the cutoff.
It sorts all reports by creation time before assigning incident IDs.

The [CSV requirements](requirements.md) define the boundary between the
generator and future application code. Running the application should never
regenerate the data.

## Proposed Week 1 data flow

Ingestion uses December 13, 2026 for the default CSV and requires an explicit
snapshot date for uploads. It includes the entire snapshot day in UTC for
both creation and resolution. Callers must supply only synthetic or approved
non-confidential data. CSV validation cannot detect confidential content.

```mermaid
flowchart TD
    U[User] -->|Upload, filters, questions| UI[Streamlit UI]
    CSV[Default incident CSV] --> I[CSV ingestion]
    UI -->|Uploaded CSV| I
    I -->|Validation errors| UI
    I -->|Validated DataFrame| A[Deterministic analytics]
    UI -->|Filters| A
    A -->|Filtered records and metrics| UI
    UI -->|Sanitised question and approved evidence| G[GenAI service]
    G -->|Bounded request| API[External LLM API]
    API -->|Response and usage| G
    G -->|Validated narrative or error| UI
    UI -->|Dashboard, records and answers| U
```

## Proposed project structure

| Path | Responsibility |
| --- | --- |
| `app.py` | Streamlit entry point. Select the default file or upload, collect filters and questions, and render charts, records and labelled AI output. |
| `src/data_loader.py` | Read UTF-8 CSV with pandas. Validate schema, IDs, allowed values and lifecycle rules. Parse ISO 8601 timestamps as UTC and return a DataFrame or row and field errors. |
| `src/analytics.py` | Filter records and compute KPIs, trends and recurring issues without network calls or UI state. |
| `src/llm_service.py` | Isolate provider calls, enforce evidence limits, validate responses, handle errors and track usage. |
| `src/models.py` | Define Pydantic models for structured answers, findings, recommendations and evidence references. |
| `src/prompts.py` | Hold reusable templates for summaries and Q&A, including instructions for insufficient evidence. |
| `tests/` | Run automated pytest checks for ingestion, analytics and AI behaviour. |
| `.env.example` | List environment variable names with empty values and no credentials. |

## Low-level designs

- [Data loader](data_loader_design.md) covers CSV validation and snapshot rules.
- [Analytics](analytics_design.md) covers filtering, metrics and aggregate evidence.

## Metric definitions

Use the same filtered set for the dashboard and narrative. Count each ID once
on its UTC creation date. Count each status separately and count P1 across
all selected statuses. Backlog is the number of Open and In Progress rows
in the selected cohort at the dataset snapshot date. A creation-date filter
selects the cohort. It cannot reconstruct backlog on earlier dates.

Group repeated incidents by service and title, retaining
groups with at least two IDs. A repeated symptom alone does not prove a cause.

Compute mean time to resolution from resolved rows only, averaging
`resolved_at - created_at` in hours. Display the resolved count alongside
the mean. If no rows qualify, show the mean as unavailable.

## Week 1 GenAI safeguards

- **Access and privacy.** Read the API key from the environment inside the
  service. Keep local credentials out of version control. Sanitise questions
  and history before sending them. Allow only approved aggregate metrics and
  necessary non-sensitive evidence IDs as incident data. Never send raw rows,
  descriptions, resolution notes or secrets in prompts.
- **Context and cost.** Call the API only on explicit requests. Include only
  relevant evidence and a bounded number of recent turns from the current
  session. Clear history when the dataset or filters change.
- **Grounding.** Require structured responses and validate them with Pydantic.
  Check cited IDs and metric values against the evidence actually sent.
  Withhold unsupported claims and acknowledge gaps. An ID alone cannot
  establish what happened in an incident.
- **Optional function calling.** Allowlist only `count_by_severity`. Validate
  any requested severity against P1–P4 and reject unknown arguments or functions.
  Run the calculation locally on the current filtered cohort and return only
  approved counts. The model cannot edit records or compute dashboard KPIs.
- **Monitoring and fallback.** Measure elapsed time with a monotonic clock.
  Log provider-reported input and output token counts when available, latency
  and safe error codes. Exclude credentials, prompts, responses and incident
  data. Render local results first. If credentials are missing, the API fails
  or validation fails, show a brief notice and preserve filters and results.

## Testing and later extensions

Use pytest fixtures for malformed CSVs, UTC boundaries, filtered counts,
recurring issues and MTTR with no resolved rows. Mock LLM responses to test
valid output, unsupported citations, malformed output, timeouts and usage
tracking. Check outbound payloads and logs for privacy violations.

- **Week 2 — RAG.** Add retrieval before prompt assembly under the same privacy rules.
- **Week 3 — Agentic AI.** Reuse validated, allowlisted analytics calls for guided workflows.
- **Week 4 — Evaluations.** Compare answers with known metrics and expected citations using repeatable test cases.
