# OpsPilot AI — Incident Analytics

**Week 1 · Data Analysis with Vibe Coding · Path C — Build Your Own Vibe-Coded App**

IT operations teams need to know which services have the most unresolved work,
how long incidents take to resolve and which failures keep recurring. OpsPilot AI
turns an incident CSV into an interactive dashboard so analysts can prioritize
follow-up and trace findings to individual tickets.

The Week 1 app runs locally and uses deterministic calculations. It makes no
LLM calls and requires no API key.

## Quick start

Use Python 3.11 and [uv](https://docs.astral.sh/uv/) from the project root.
Install the locked dependencies, then start Streamlit.

```bash
uv sync --locked
uv run streamlit run app.py
```

Open [localhost:8501](http://localhost:8501) or the local URL printed in the
terminal. To stop the server, press **Ctrl+C** in that terminal.

## Explore the dashboard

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

Use only synthetic or approved non-confidential data. Uploads must be UTF-8 CSVs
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

## Architecture and project structure

Streamlit passes the selected CSV to the loader. The loader validates records
and parses UTC timestamps into a pandas DataFrame. The analytics module filters
it once per selection, and Streamlit uses that same selection for KPI cards,
Plotly charts and record tables.

| Path | Role |
| --- | --- |
| `app.py` | Streamlit entry point, controls and visualizations |
| `src/data_loader.py` | CSV validation and UTC snapshot rules |
| `src/analytics.py` | Filtering, metrics and recurring groups |
| `data/` | Two ready-to-use synthetic CSVs |
| `scripts/generate_data.py` | Offline generator for the default sample |
| `tests/` | pytest coverage for ingestion and analytics |
| `pyproject.toml`, `uv.lock` | Project dependencies and locked versions |

[Architecture](docs/architecture.md) · [Data loader low-level design](docs/data_loader_design.md) · [Analytics low-level design](docs/analytics_design.md)

## Automated tests

Run the ingestion and analytics suites from the project root.

```bash
uv run python -m pytest -q
```

The 64 tests cover CSV validation, UTC boundaries, combined filters, KPI accuracy,
recurrence, empty results and preservation of the original records.

## AI-assisted development

ChatGPT helped turn the operations problem into requirements, design decisions
and acceptance checks. Codex inspected the repository, implemented each step
and ran tests. The workflow included code review, Streamlit interaction checks
and comparisons against the two synthetic datasets.

## Limitations and roadmap

Creation-date filters cannot reconstruct historical backlog. Recurrence uses
exact service and title matches, so similar wording can split groups and a
repeated symptom alone cannot establish a common cause.

Plans for later weeks include GenAI summaries and Q&A using approved evidence,
retrieval-augmented generation (RAG) for relevant documentation, agentic AI
with restricted read-only tools, and evaluations of answer accuracy and
citations. These capabilities are outside the submitted application.
