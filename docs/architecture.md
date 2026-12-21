# OpsPilot AI Week 1 dashboard architecture

## Offline data generation

`scripts/generate_data.py` writes `data/incidents.csv` offline. It first
samples backlog ages by status and severity. Unresolved P1 incidents are
at most five hours old and P2 incidents at most two days old. Older cases
are P3 or P4. These age ranges are synthetic assumptions.

The generator schedules resolved incidents on any missing UTC dates before
distributing the remainder across the full window. It samples recovery times
by severity, limiting each duration to the time left before the cutoff.
It sorts all reports by creation time before assigning incident IDs.

The [CSV requirements](requirements.md) define the boundary between the
generator and the dashboard. Running Streamlit does not regenerate data.

## Week 1 data flow

Ingestion uses December 13, 2026 for the default CSV and requires an explicit
snapshot date for uploads. It includes the entire snapshot day in UTC for
both creation and resolution. Callers must supply only trusted synthetic data. CSV validation cannot detect confidential content.

```mermaid
flowchart TD
    CSV["Default or uploaded synthetic CSV"] --> Load["Validate schema, snapshot and incident fields"]
    Load -->|Invalid| Error["Show local validation errors"]
    Load -->|Valid| Filter["Apply dashboard filters"]
    Filter --> Metrics["Compute KPIs and charts locally"]
    Filter --> Records["Inspect recurring groups and incident records"]
```

The analytics sidebar stays mounted when hidden on the chat tab. This
preserves selections. The [Week 2 architecture](week2_architecture.md)
describes the independent Markdown chat. No analytics output enters chat.

## Dashboard components

| Path | Responsibility |
| --- | --- |
| `app.py` | Streamlit navigation, source selection, filters, charts and record inspection. |
| `src/data_loader.py` | Validate CSV structure, timestamps and incident lifecycle. |
| `src/analytics.py` | Filter records and compute metrics without network calls or UI state. |
| `src/demo.css` | Shared typography and analytics sidebar visibility. |

## Low-level designs

- [Data loader](data_loader_design.md) covers CSV validation and snapshot rules.
- [Analytics](analytics_design.md) covers filtering, metrics and aggregate evidence.

## Metric definitions

Use the same filtered set for the dashboard views. Count each ID once
on its UTC creation date. Count each status separately and count P1 across
all selected statuses. Backlog is the number of Open and In Progress rows
in the selected cohort at the dataset snapshot date. A creation-date filter
selects the cohort. It cannot reconstruct backlog on earlier dates.

Group repeated incidents by service and title, retaining
groups with at least two IDs. A repeated symptom alone does not prove a cause.

Compute mean time to resolution from resolved rows only, averaging
`resolved_at - created_at` in hours. Display the resolved count alongside
the mean. If no rows qualify, show the mean as unavailable.

## Deferred analytics AI safeguards

The following design applies only to a potential future analytics integration
(FR6–FR9). No such provider calls or function tools run in the dashboard.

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

## Testing

Dashboard tests cover CSV validation, UTC boundaries, filtering, recurrence
and MTTR. See the [README](../README.md) for offline test commands and
expected results for both synthetic datasets.
