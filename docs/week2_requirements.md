# OpsPilot AI Week 2 requirements

Week 2 adds document-based question answering to the [Week 1 dashboard](requirements.md).
An operator should be able to tell what happened in a past incident, which
procedure applies today and what evidence is still missing. The requirements below define intended behaviour.
The [architecture](week2_architecture.md) describes the implementation.

## Delivery status

| Area | Implemented behaviour and remaining gaps |
| --- | --- |
| FR1–FR5 | Local Markdown ingestion, deterministic cleaning, chunk checks, vector reuse and revision-pinned retrieval are implemented. Scheduling requires a running foreground process. Inspection reports scan age. Chat has no stale-index warning. |
| FR6–FR7 | Four modes are available. Only the default quality mode consolidates duplicates and adds complementary passages. Heuristics can still miss relevant evidence or conflicts. |
| FR8–FR9 | Authorised chat supports local answers, clarification, insufficient evidence and screened generation. Passage IDs resolve locally. Separate model review checks support and completeness but can accept incorrect claims. A labelled evidence-only response may be incomplete and earns no answer credit. |
| FR10 | The [baseline](week2_evaluation.md) covered all four modes. The [frozen evaluation](week2_frozen_mini_evaluation.md) tested quality mode only and preceded the final embedding safeguards. |
| FR11 | Deferred. CLI inspection provides counts and integrity checks without a graphical inspector. |
| FR12–FR13 | Structured events and a shared local cost ledger support diagnostics. Service timing excludes rendering. Analytics remains independent of chat and its credentials. |

## Functional requirements

### FR1 — Ingestion · Data collection

On every scan, dynamically discover and load synthetic Markdown documents in
the runbooks, postmortems and troubleshooting folders under `data/knowledge_base/`.
The initial corpus contains 15 documents, five per folder. Ingestion must not
enforce a fixed total or per-folder count. Local files simulate Confluence
and ServiceNow. Source connectors supply content and provenance through
a common interface so downstream
processing remains independent of the source. Exclude CSVs, uploads, reviewer
material and the rest of the repository.

### FR2 — Ingestion · Real-world data quality handling

Preserve raw documents and trace every transformation to its original section.
Recover malformed content where possible, record unknown metadata, normalise
known service aliases and distinguish obsolete instructions from valid history.
Detect exact copies and near-duplicates without losing divergent instructions
or source references. Reduce boilerplate and repetitive logs while retaining
codes, timestamps, exceptions, thresholds, approvals and stop conditions.

### FR3 — Ingestion · Incremental refresh

Support an initial load, a scheduled refresh every 24 hours and manual refresh.
Compare content hashes against an ingestion manifest to detect additions and
changes. Remove confirmed deletions only after a complete source scan.
Reuse unchanged embeddings when the embedded text and model are unchanged.
A failed refresh must leave a consistent searchable corpus.

### FR4 — Ingestion · Chunking and indexing

Extract metadata and split by section, preserving parent headings, literal
section labels and source references. Check chunk quality before embedding.
Persist text, vectors and metadata in one ChromaDB collection. Keep BM25
synchronised with the same successfully published chunks. Before each query,
Streamlit must check the latest published manifest revision and use that
revision for both ChromaDB and BM25, including after scheduled and manual
refreshes. Rebuild any stale in-memory BM25 index before serving the query.

### FR5 — Ingestion · Real-world data quality testing

Exercise all ten cases D1–D10 in the [reviewer reference](knowledge_base_ground_truth.md).
Compare the originals with the processed chunks and their provenance. Check
for lost facts, changed meaning or lost attribution after cleaning,
deduplication and summarisation. The architecture lists the expected outcomes.

### FR6 — RAG Retrieval · Search strategies

Support dense search, BM25 keyword search and hybrid search using Reciprocal
Rank Fusion (RRF). Preserve technical identifiers and apply applicable metadata
filters to both paths. Start with configurable top-k values of 10 per path,
RRF constant 60 and up to 5 chunks in the final context.

### FR7 — RAG Retrieval · Real-world evidence handling

Assess relevance, applicability, authority and freshness for the question.
Remove irrelevant evidence and count duplicates once. Retain complementary
sources, distinguish historical facts from current instructions and flag
unresolved conflicts or incomplete evidence. Similarity alone cannot establish
that the evidence supports an answer.

### FR8 — RAG Generation · Context engineering

Combine system instructions, the current query, bounded relevant conversation
history and selected evidence. Ground factual claims in supplied passages.
Programmatically verify that each cited document and section appears in the
supplied evidence. Separately assess whether the passage supports the claim
and any conditions that limit the recommendation. A valid reference alone
does not establish semantic support.

### FR9 — RAG Conversation · Interactive chat

Support follow-ups in the current session. Ask a targeted question when the
service, operation or incident is ambiguous. Give conditional guidance where
supported and abstain on missing facts. Never transfer a resolved incident's
diagnosis to an open case.

### FR10 — RAG Evaluation · Real-world testing

Run all 24 evaluation questions across four configurations on the same frozen
sources. Compare dense only, BM25 only, hybrid with RRF and hybrid with RRF
plus evidence quality filtering. Cover all nine retrieval challenges R1–R9.
Measure Precision@k, Recall@k, MRR, faithfulness, answer correctness, citation
accuracy, claim support, latency and cost. Score alternative evidence and
required complementary evidence separately. Keep reviewer answers out of
search, summaries and generation prompts.

### FR11 — UI · ChromaDB Inspector (optional)

If time permits, provide read-only inspection of stored text chunks, vectors
and metadata. The inspector provides no editing or indexing controls.

### FR12 — Observability · End-to-end traceability

Correlate ingestion decisions, retrieval scores and ranks, discarded chunk IDs
and reasons, context selection, errors, latency, token usage and costs.
Trace decisions without logging credentials, sensitive content or raw prompts.

### FR13 — Integration · Week 1 compatibility

Preserve the existing Streamlit dashboard, CSV validation and uploads,
filters, deterministic analytics, charts and incident inspection. Keep them
usable without an index, network connection or model credentials. Neither the
default incident CSV nor uploads enter the vector or keyword index.

## Non-functional requirements

The [evaluation plan](week2_architecture.md#evaluation-plan) defines the targets.
The frozen run missed the faithfulness target (13/14 supported assertion
blocks overall, 3/4 generated). Its 4.12 s service p95 excluded fresh query
embeddings and Streamlit rendering. End-to-end latency and source-change
freshness remain unverified. The local spending guard covers calls using
the same ledger only.

| Quality | Target or constraint |
| --- | --- |
| Faithfulness | At least 95% of evaluated factual claims supported by supplied evidence. |
| Responsiveness | Provisional p95 of 10 seconds or less from query submission to the displayed result. |
| Freshness | Target publication within 24 hours of a source change while scheduling is operational. Surface stale results and missed refreshes. |
| Reliability | Bound provider timeouts and retries. Explain failures safely and preserve local functionality. |
| Security | Protect credentials, sanitise inputs and treat retrieved content as untrusted data. Resist prompt injection. |
| Observability | Use structured logs with correlation IDs and safe fields only. |
| Cost | Keep total API expenditure within the available $10 budget, including ingestion, queries, evaluation and retries. |
| Maintainability | Separate configurable, testable components so retrieval and provider choices can change independently. |
| Extensibility | Keep source and service interfaces reusable for future enterprise connectors and agentic AI. |

## Scope boundary

Direct structured CSV retrieval, Langfuse integration and the ChromaDB Inspector
remain deferred. CSV retrieval would remain separate from document
indexing and the 24-question evaluation. GraphRAG, Agentic RAG, enterprise
authentication, semantic caching, live enterprise API connectors and advanced
reranking are outside Week 2.
