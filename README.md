# OpsPilot AI — Incident analytics, troubleshooting and investigation

**Week 3 · Local educational prototype for synthetic data.** Independently
verify every answer against the source documents before acting. The application
cannot change operational systems. It can produce incorrect advice, and it
writes a local knowledge index, expenditure records, investigation checkpoints
and human-approved simulated tickets.

The **Incident analytics** tab runs locally without an API key. The
**Troubleshooting chat** tab uses retrieval-augmented generation (RAG) over
synthetic Markdown. Chat does not read the dashboard CSV, uploads or filters.
**Incident Investigation** uses four read-only tools over bundled synthetic
incidents and knowledge documents. It never reads uploaded data or dashboard
filters. Use the demo locally with trusted data only. Review the
[dependency advisories and operating limits](docs/week2_security.md) before setup.

## Local setup

Use Python 3.11 and [uv](https://docs.astral.sh/uv/) from the project root
on macOS or Linux. Week 2 uses POSIX file locks. Native Windows is unsupported.
Install the locked dependencies, run the offline suite and start Streamlit.

```bash
uv sync --locked
uv run --locked python -m pytest -q
uv run --locked streamlit run app.py --server.address 127.0.0.1
```

Open [localhost:8501](http://localhost:8501). Stop the server with Ctrl+C.
The dashboard and offline tests do not require OpenRouter, a prebuilt database
or private evaluation files.

## Enable chat and investigation

1. Copy the template only if you have no local configuration. Keep the key
   in your private environment or the ignored file. Never paste it into chat.
   The template uses OpenRouter, `openai/text-embedding-3-small` and
   `openai/gpt-4.1-mini`.

   ```bash
   if [ ! -e .env ]; then (umask 077 && cp .env.example .env); fi
   ```

2. Set `OPENROUTER_API_KEY` privately. Check the three synthetic source folders
   under `data/knowledge_base/` before running ingestion. The following refresh
   **authorises paid embedding requests** for unique text without reusable
   vectors. Screening checks for credential patterns and embedded CSV records.
   It cannot certify that a document is safe to share. Inspection
   is local. Private indexes and checkpoints are excluded from Git.

   ```bash
   uv run --locked python -m scripts.ingest refresh --retries 0
   uv run --locked python -m scripts.ingest inspect
   ```

3. Start Streamlit as above. In **Troubleshooting chat**, select a mode and
   explicitly authorise transmission of synthetic questions, relevant history
   and evidence. Try “Which run held EV-LS-803 and how was recovery proved?”
   Verification can also send a screened draft. BM25 skips query embeddings.
   All modes can incur generation and verification charges. Clear the conversation to reset
   the session history.

The application accounts for provider calls against a local $10 limit shared
by ingestion, chat and investigation. This does not limit independent account use. See
[ingestion operations](docs/week2_ingestion.md) for incremental refresh,
failure recovery and the optional foreground scheduler.

## Investigate a synthetic incident

Use the same OpenRouter configuration and published index described above.
Before a knowledge demo, run `uv run --locked python -m scripts.ingest inspect`.
Check for `stale: false` and a successful scan in the last 24 hours. If stale
or unknown, review the sources and use the authorised refresh procedure above.
A new scan can restore freshness without changing the index revision.
Open **Incident Investigation**. Check the authorisation box, enter a question
and select **Start investigation**. A single submission can incur several paid
model and embedding requests within the [graph limits](docs/week3/week3_architecture.md#defaults-and-trade-offs).
Opening a tab or checking consent alone sends nothing.

| Suggested demo input | Expected observation |
| --- | --- |
| What is the status of the incident? | Ask for the incident ID locally. Renew consent and enter `INC-2026-0001` to resume and confirm Resolved. |
| What is the status of INC-2026-0001? | Ember Vault, P3, Resolved |
| How many Ember Vault incidents are in the snapshot? | 29 |
| Count Ember Vault incidents and find approved snapshot recovery sections in RB-EV. | 29 incidents and approved references from RB-EV E1–E4 when fresh. |
| Escalate INC-2026-0200 for human review. | Reed Ledger, P1, Open. Review the proposal before deciding whether to create a simulated ticket. |

These are suggested inputs. Tool selection and reference order may vary.
The two [final live retests](docs/week3/week3_evaluation_and_learnings.md)
completed in 4.31 s and 7.20 s of active time respectively for clarification
and combined analytics with retrieval. Together they cost $0.00289768.
Successful collection does not establish diagnostic or recommendation accuracy.
See the [requirements](docs/week3/week3_requirements.md),
[architecture](docs/week3/week3_architecture.md), [tool contracts](docs/week3/week3_tools.md)
and [runtime prompt](docs/week3/week3_prompts.md).

- Inspect **Findings** and **Investigation trace** for sources, tool status,
  elapsed time, tokens and charges. Retained tool evidence can be useful even
  if the investigation did not complete.
- For clarification, authorise the next step separately, enter the requested
  detail and select **Continue investigation**.
- If a proposal appears, review its complete contents. **Approve** creates a
  simulated local ticket and displays its ID. **Reject** creates none.
  Neither decision contacts OpenRouter or a real ticketing service.
- **New investigation** discards the current session view and pending access.
  It does not delete SQLite records or reverse a ticket. Reloading or losing
  the browser session can also lose access to a paused investigation.

[Week 3 security and limitations](docs/week3/week3_security.md) describe
the private local store and trusted single-user session boundary.

## How Week 2 works

| Stage | Behaviour |
| --- | --- |
| Ingestion | Discover runbooks, postmortems and guides dynamically. Parse and validate YAML, screen inputs, repair working copies and split by section. Preserve the original files and provenance. |
| Index | Reuse compatible embeddings for identical text. Publish one persistent ChromaDB collection and a matching BM25 revision through a verified manifest. |
| Retrieval | Choose dense, BM25, hybrid reciprocal rank fusion or the default hybrid with evidence checks. Both searches share one revision. At most five passages enter the answer context. |
| Local decisions | The app can return cited incident facts, identify missing ownership, ask for clarification or report insufficient evidence before generation. |
| Generated answer | Resolve the model’s passage IDs to document and section labels. Screen the draft and check operational constraints. A second GPT-4.1-mini request must confirm support and completeness before release. |
| Source evidence only | If validation fails, the app can show eligible source passages or withhold the answer. These excerpts may be incomplete and do not authorise a change. |

The **Evidence reviewed** panel shows passages considered for the turn.
Only the references attached to an answer identify its cited sources.

The [requirements](docs/week2_requirements.md) and [architecture](docs/week2_architecture.md)
distinguish implemented behaviour from unmet targets. The [reviewer reference](docs/knowledge_base_ground_truth.md)
is for offline scoring. Its expected answers are excluded from the indexes and
model inputs.

## Week 2 evaluation and limitations

The [frozen GPT-4.1-mini evaluation](docs/week2_frozen_mini_evaluation.md)
used 24 synthetic questions, cached embeddings and quality-mode retrieval.
These are historical results from before submission screening. No new live
evaluation was run for the security changes.

| Measure | Observed |
| --- | --- |
| Retrieval | 95.36% recall@5 and 52.17% precision@5 on 23 scorable questions |
| Strict overall correctness | 6/24, including three local factual answers and two clarifications |
| Generated answers | Four released, one correct, two partial and one materially wrong |
| Evidence-only responses | Six complete, seven incomplete and one unhelpful. No generation credit. |
| Faithfulness | 75% generated, 92.9% combined, below the 95% goal |
| Service latency and spend | 4.12 s p95 excluding display and fresh embeddings, $0.0150256 in chat calls |

A model described a recommended staged restart as completed. Several safe
decisions were left to the reader. No tested operational question received
a fully verified generated decision in that run. A valid citation does not
establish that a claim is true. Do not use this prototype for production
decisions, real incidents or unattended changes.

See the [four-mode baseline](docs/week2_evaluation.md) and
[model comparison](docs/week2_generation_model_comparison.md). Historical
live evaluations relied on private checkpoints. The offline tests use
temporary databases and mocked providers.

## Explore the dashboard

Select **Incident analytics** to access the dataset selector, upload and
filters. Switching to either other tab hides these controls and preserves selections.

1. **Filter the records.** Select an inclusive UTC creation date range, severity,
   service, status or assigned team in the sidebar. Empty category selections
   include all values. Every view updates together. Choose **Reset filters** to
   restore the full dataset.
2. **Compare workload.** Review the KPI cards, hover over daily incident counts
   and compare the severity distribution, service volume and backlog. The daily chart includes
   days with zero incidents.
3. **Investigate recurring incidents.** Select one row under **Recurring incidents**
   to see the IDs behind a service and title reported at least twice.
4. **Inspect a ticket.** Find a supporting ID in **Incident explorer** and select
   its row to see all fields, including the description, cause and resolution notes.

## Verify both datasets

The **snapshot date** is the dataset's reporting cutoff. It includes the entire
selected UTC day and stays fixed regardless of today's date.

- **Default sample** — Leave **Synthetic sample** selected. The app automatically loads
  [incidents.csv](data/incidents.csv) with the December 13, 2026 snapshot.
- **Test upload** — Select **Upload CSV**, choose [incidents_test.csv](data/incidents_test.csv)
  and manually set **Snapshot date (UTC)** to **December 13, 2026**.

Use only trusted synthetic data for this prototype. Uploads must be UTF-8 CSVs
up to 5 MB and follow the [12-column schema](docs/requirements.md#csv-validation).
Validation reports file or field errors but cannot detect confidential content.

### Expected results with filters reset

These values were verified against both CSVs using the project loader and analytics.

| Metric | Default sample | Test upload |
| --- | ---: | ---: |
| Total incidents | 200 | 25 |
| Open | 15 | 4 |
| In progress | 25 | 6 |
| Resolved | 160 | 15 |
| Unresolved backlog | 40 | 10 |
| P1 critical | 10 | 3 |
| Resolution rate | 80.0% | 60.0% |
| Mean time to resolution (MTTR) | 57.4 h | 12.0 h |
| Recurring groups | 10 | 7 |
| Incidents in recurring groups | 200 | 22 |

Backlog counts Open and In Progress incidents at the snapshot. Resolution rate
is the resolved share of the selection. MTTR averages elapsed hours for resolved
incidents only. Select **Open** on the test upload to verify four matching
incidents and an unavailable MTTR.

## Dashboard design and limits

The [Week 1 architecture](docs/architecture.md), [CSV validation](docs/data_loader_design.md)
and [analytics design](docs/analytics_design.md) describe the local dashboard.
Creation-date filters cannot reconstruct historical backlog. Recurrence uses
exact service and title matches, so a repeated symptom need not share a cause.

## AI-assisted development

ChatGPT assisted with requirements and design. Codex assisted with implementation,
testing and review. The evaluation includes assisted judgments against the
synthetic reference, without independent human adjudication.
