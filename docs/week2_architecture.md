# OpsPilot AI Week 2 architecture

This document describes the committed synthetic-data prototype. The
[requirements](week2_requirements.md) distinguish targets from observed
results. The [Week 1 dashboard](architecture.md) remains local. Chat cannot
execute changes. Independently verify all answers and source excerpts.

## Application boundary · FR1, FR11, FR13

```mermaid
flowchart TD
    UI["Streamlit"] --> Dashboard["Week 1 dashboard"]
    Dashboard --> Loader["CSV validation and filters"]
    CSV["Default or uploaded CSV"] --> Loader
    Loader --> Analytics["Deterministic analytics and incident explorer"]
    UI --> Chat["Week 2 chat"]
    Chat --> Consent["Explicit consent and query screening"]
    Consent --> Search["Evidence retrieval"]
    Files["Synthetic Markdown"] --> Refresh["CLI ingestion and refresh"]
    Refresh --> Corpus["Published ChromaDB records and matching in-memory BM25"]
    Corpus --> Search
    Search --> Decide["Local decision or generation and validation"]
    Decide --> Display["Answer, source evidence only, clarification, insufficient evidence or error"]
```

The analytics sidebar stays mounted but hidden during chat to preserve
selections. Chat reads no dashboard state. Only a new authorised submission
starts retrieval. Reruns display saved turns. A missing key or unavailable
index leaves analytics usable. CLI inspection reports index statistics.
There is no graphical collection inspector.

Only the three source folders under `data/knowledge_base/` supply evidence.
The [reviewer reference](knowledge_base_ground_truth.md) is for offline scoring.
No reviewer notes, expected answers, CSV rows or uploads enter either index,
summaries or model prompts. For evaluation, supply only the question as user
input. The synthetic incident cutoff is the end of 13 December 2026 UTC.

### Technology and configuration

| Component | Implementation |
| --- | --- |
| Runtime and UI | Python 3.11 and Streamlit reuse the existing application environment. |
| Processing | PyYAML safe loading parses front matter. Separate validation checks fields and types. LangChain splitters handle headings and long sections. |
| Retrieval | The native ChromaDB persistent client provides dense search. Rank-BM25 preserves exact identifier matches. |
| Embeddings | OpenRouter with `EMBEDDING_MODEL=openai/text-embedding-3-small` produces 1,536 dimensions. |
| Generation | OpenRouter with `LLM_MODEL=openai/gpt-4.1-mini` supplies chat completions. |
| Operations | Python logging for structured events and pytest for offline tests with provider doubles. Langfuse is deferred. |

[Embedding](../src/embeddings.py) and [chat](../src/chat_model.py) adapters
use HTTPX directly. Process variables override the ignored local `.env`.
Keep `OPENROUTER_API_KEY` server-side. The adapters restrict
`OPENROUTER_BASE_URL` to OpenRouter. Chat accepts only the model above for
both generation and verification. Embedding dispatch requires a reviewed
price ceiling. A different embedding configuration requires an explicit
rebuild even at the same dimension. Chat settings do not determine vector identity.

## Ingestion and refresh · FR1–FR5

```mermaid
flowchart TD
    Trigger["Initial, manual or scheduled refresh"] --> Scan["Lock index, check manifest and scan all sources"]
    Scan --> Safe{"Complete, valid and screened?"}
    Safe -->|No| Abort["Stop before publication and retain prior revision"]
    Safe -->|Yes| Process["Clean all working copies, resolve links and check chunks"]
    Process --> Plan["Compare source hashes and proposed IDs, omit confirmed deletions"]
    Plan --> Embed["Reuse compatible vectors and embed unique missing texts"]
    Embed --> Stage["Stage new IDs, verify stored records and build BM25"]
    Stage --> Changed{"Snapshot changed?"}
    Stage -->|Verification failure| Abort
    Changed -->|Yes| Publish["Atomically publish manifest"]
    Changed -->|No| Health["Update scan health separately"]
    Publish --> Health
    Health --> Retire["Retire inactive records"]
```

[Document loading](../src/document_loader.py) discovers Markdown files in
three folders on every scan. The initial 15 files (five per folder) are
examples, never a completeness check. The connector returns bytes, relative
path and type. The loader hashes the original bytes, checks duplicate YAML
keys, safely parses front matter and validates identity, fields and scope.
Only a complete listing can confirm deletions. A missing manifest with
existing records blocks refresh, including rebuilds.

Before cleaning, ingestion screens headers and bodies for credentials and
bodies for embedded CSV records. The adapter also screens outbound texts, including query embeddings,
before dispatch. Credential and CSV patterns can miss disguised data.
Only authorised synthetic sources belong in these folders.

### Preservation and quality checks

[Cleaning](../src/document_cleaner.py) revisits even unchanged neighbours
for duplicate links and effective supersession. It factors repeated text
out of timestamped logs deterministically. No model summarises the corpus.
[Chunking](../src/document_chunker.py) checks heading hierarchy and source
coverage. Recursive splitting targets 1,100 characters including the heading
with up to 120 characters of body overlap. Protected blocks can exceed the
target. Offsets, section spans and transformation records support review.
Structural checks cannot establish that every operational condition survives
selection. The following cases are regression expectations.

| Test | What must survive processing |
| --- | --- |
| D1 · Exact copy | RB-QD Q2 and TG-QD Q2 count once. Preserve both references and the distinct TG-QD Q3 search guidance. |
| D2 · Near-duplicates | Compare TG-RL and RB-RL by section. Keep contract numbers, divergent second paragraphs and RB-RL L5. |
| D3 · Superseded document | Preserve TG-RL through 22 September as history. From 23 September 2026 RB-RL governs currency mapping and original-key replay. |
| D4 · Stale section | Mark only TG-QD Q4 obsolete. RB-QD Q4 controls restart despite equal update dates. Retain Q1–Q3 and Q5. |
| D5 · Missing owner | TG-QD owner remains unknown. A Collaboration routing hint cannot fill the source field. |
| D6 · Service alias | Map EmberVault to Ember Vault for matching and retain the original spelling. |
| D7 · Broken layout | Recover literal `##E3` in TG-EV. Keep the extra Writer cell about checking both nodes attached to the row. |
| D8 · Boilerplate | Remove repeated copies of the storage banner and print warning without deleting diagnostic repetitions or provenance. |
| D9 · Repetitive log | Compare PM-QD Q2 with all nine entries. Preserve the pause, first success with 780 seconds outstanding, clearance and limited restart with times. Keep the original timeline available. |
| D10 · Incomplete draft | Keep TG-DR D3's absent counter, pending ceiling and missing attachment explicit. Never infer a setting or approval. |

### Storage and publication

Use **one persistent ChromaDB collection** for all document types. This allows
cross-service evidence to be retrieved together. Store distinct source
occurrences so filtering and attribution survive deduplication. Reuse identical
vectors and collapse equivalent passages during quality-mode selection.

| Record | Contents |
| --- | --- |
| Chroma payload | Deterministic chunk ID, section text and embedding vector. |
| Provenance | `document_id`, `document_type`, `source_system`, `source_path`, `section`, source span and version. |
| Applicability | `service`, raw service, `owner` when known, `document_status`, `section_status`, `last_updated` and `access_scope` defaulting to `public_synthetic`. |
| Change tracking | `version`, `content_hash` of embedded text and UTC ingestion timestamp. |
| Manifest | Source hashes, published record IDs, chunk IDs and text, metadata and vector checksums, transformation and duplicate links, embedding configuration and active snapshot identifier. |

Derive each ID deterministically from source identity, section, position,
text hash and metadata revision. Exclude wall-clock ingestion time. A changed
record gets a new ID so staging cannot overwrite a published record. An
unknown owner can be omitted in storage and shown as unknown. Missing scope defaults
to `public_synthetic`. Other scopes fail validation. This source restriction
provides no user authentication or tenant isolation. Physical Chroma IDs
hash the embedding configuration with the logical chunk ID.

Stage new records in the same collection. Build BM25 from the exact text read
back for the proposed IDs. Verify IDs and hashes against the manifest, not
just counts. Scheduled and manual refreshes use the same publication lock.
For a changed snapshot, atomically replace the active manifest with the new
snapshot revision and switch the publisher's in-memory BM25 index. Failed
staging leaves the previous revision active.

[KnowledgeIndex](../src/knowledge_index.py) holds an exclusive lock throughout
refresh, including provider calls. Readers hold a shared lock during retrieval,
read the manifest and check model compatibility. A new index instance or
revision rebuilds BM25 from verified records in sorted physical ID order.
Streamlit creates an instance per submission. Both paths use the pinned IDs.
Generation uses the retrieved copies after the reader exits.

Successful scans update `scan.json` even without a revision change. A failed
health write after publication leaves the new revision active. The foreground
[scheduler and inspection commands](week2_ingestion.md) track scan age and
scan-to-publication time. They cannot guarantee publication within 24 hours
of a source edit or alert chat users to a missed scan.

## Retrieval and conversation · FR6–FR9

```mermaid
flowchart TD
    Query["Screen query and resolve follow-up"] --> Filter["Pin revision and apply supplied metadata filters"]
    Filter -->|Dense or hybrid| Dense["Embed query and rank Chroma IDs"]
    Filter -->|BM25 or hybrid| Sparse["Score matching BM25 rows"]
    Dense -->|Dense only| Select["Take ranked results"]
    Sparse -->|BM25 only| Select
    Dense -->|Hybrid modes| Fuse["Reciprocal rank fusion"]
    Sparse -->|Hybrid modes| Fuse
    Fuse -->|Hybrid| Select
    Fuse -->|Quality| Quality["Check applicability, add companions and consolidate duplicates"]
    Quality --> Pack["Flag gaps, screen passages and pack whole chunks"]
    Select --> Pack
    Pack --> Gate{"Local decision?"}
    Gate -->|Yes| Local["Case extracts, missing owner, clarification or insufficient evidence"]
    Gate -->|No| Generate["Request JSON answer and evidence IDs"]
```

[Retrieval](../src/retrieval.py) normalises whitespace and Unicode, preserves
case for embeddings and case-folds keyword tokens such as `QD-IDX-429`.
Only BM25 retrieval skips the query embedding. It excludes rows without a
matching non-stopword token. Dense similarity is `1 / (1 + distance)`.
Exact conjunctive metadata filters are available to callers before ranking.
Chat offers mode selection and never imports dashboard filters.

| Configurable parameter | Initial value | Purpose |
| --- | ---: | --- |
| Dense top-k | 10 | Retrieve paraphrases with the index embedding model. |
| BM25 top-k | 10 | Recover exact codes, names and case references. |
| RRF constant | 60 | Fuse one-based ranks without comparing unlike score scales. |
| Final context | Up to 5 chunks | Bound evidence volume and leave room for complementary sources. |

For each candidate sum `1 / (60 + rank)` across lists in which it appears.
Missing ranks contribute zero. Keep the component ranks for inspection.
RRF combines rankings cheaply but cannot tell whether a procedure applies.

**Quality mode** uses identifier matches, service, incident links, status
and dates to distinguish current guidance, history and contrasting codes.
It can add complementary records from the eligible snapshot outside both
shortlists. These have no channel ranks and zero fusion score. Identical text
with compatible scope retains alternative references. Other modes keep rank
order. All modes produce advisory flags. These heuristics can miss conflicts
or exclude useful evidence.

### Generation, validation and fallback

[Chat](../src/chat_ui.py) retains six session turns until cleared or displaced.
[Troubleshooting](../src/troubleshooting.py) rejects unsafe or oversized input
(maximum 2,000 characters). A follow-up can append the previous relevant
question to the search. Only screened public synthetic passages are eligible.
Future sections are excluded and superseded sections require historical intent.
The system prompt is separate from untrusted JSON containing the question,
flags, passages and up to three relevant prior answer or clarification turns.
Whole passages take priority over history within a conservative 12,000-token
budget estimated from UTF-8 bytes plus framing, including up to 600 generation output tokens.

Local checks can ask for clarification or withhold guidance on conflicting,
missing or unauthorised evidence. Case extracts can distinguish unresolved
facts from documented outcomes. A single source with no recorded owner can
produce a local answer. These outcomes bypass generation and verification.

```mermaid
flowchart TD
    Draft["Generation request"] -->|Provider failure| Error["Safe error"]
    Draft -->|JSON returned| Parse{"Valid draft?"}
    Parse -->|No| Filter["Filter cited passages or use packed set if unresolved"]
    Parse -->|Clarify or insufficient| Notice["Display local wording"]
    Parse -->|Answer| Resolve{"Unique IDs in packed context?"}
    Resolve -->|No| Filter
    Resolve -->|Yes| Check{"Privacy and deterministic checks pass?"}
    Check -->|No| Filter
    Check -->|Yes| Verify{"Verifier confirms support and completeness?"}
    Verify -->|Yes| Answer["Display synthesis with resolved references"]
    Verify -->|No, invalid or unavailable| Filter
    Filter --> Eligible{"Eligible excerpts remain?"}
    Eligible -->|Yes| Evidence["Source evidence only, no authorisation"]
    Eligible -->|No| Stop["Insufficient evidence"]
```

1. **Reference validation.** Each passage gets a stable ID derived from its
   chunk ID. The model returns a short answer and IDs, without copying quotes
   or classifying claims. Unknown, duplicate or ambiguous IDs fail resolution.
   The application derives document and literal section labels from the cited
   records. A valid reference establishes membership only.
2. **Local checks.** Screen the draft before forwarding it. Reject suspected
   credentials, CSV records and incident identities absent from cited public
   passages. [Answer checks](../src/answer_checks.py) look for changed quantities,
   attribution and recovery errors, premature advice and missing applicable
   approvals, prerequisites or stop conditions. These are heuristic vetoes.
3. **Semantic review.** A separate request to the same model receives the
   screened answer and only the cited subset as evidence. Both `supported`
   and `complete` must be boolean true. Verification allows up to 128 output
   tokens. It can still accept a false claim. Rejected drafts are withheld
   as a whole, without extracting model-written partial claims.
4. **Evidence only.** On failed draft checks, verification context overflow or
   unavailable verification, filter the cited set (packed set if unresolved)
   by status and query-term overlap. Exclude contrast-only passages, duplicate
   text and unsafe runbook fragments such as continuations. Display labelled
   source text with a warning or report insufficient evidence. An excerpt can
   omit essential context. It earns no generation credit. The separate
   “Evidence reviewed” panel shows packed context, which may include uncited
   passages.

## Observability and failure handling · FR12

```mermaid
flowchart TD
    Ingest["Refresh decisions and publication"] --> Events["Structured events with correlation IDs"]
    Retrieve["Candidate ranks, exclusions and context IDs"] --> Events
    Respond["Validation, errors, latency and usage"] --> Events
    Events --> Logs["Redacted Python logs"]
    Logs --> Review["Offline evaluation and cost review"]
    Cases["Reviewer evidence and expected outcomes"] --> Review
    Results["Ranked IDs and answers under review"] --> Review
```

Structured Python events correlate refreshes and requests with safe IDs,
ranks, decisions, exclusion codes, timings and provider usage. Prompts,
document text and rejected prose stay out of these events. Private evaluation
checkpoints are separate from application logging. Chat timings end before
Streamlit rendering.

The adapters default to one transient retry and HTTP operation timeouts of
30 seconds for embeddings and 15 seconds for chat. These are per-operation
limits, not a total turn deadline. Each attempt reserves against the shared
local **$10** ledger and reconciles reported cost. Unknown charges remain
reserved. Independent provider activity is invisible to the ledger.

## Evaluation plan

### Controlled comparison · FR5, FR10

The [baseline](week2_evaluation.md) compared 24 questions across four modes
(96 runs) with frozen inputs and shared query embeddings. Later changes to
selection and validation were evaluated separately. The [frozen mini run](week2_frozen_mini_evaluation.md)
covered quality mode only, before submission screening. Its results cannot
establish current four-mode performance.

| Configuration | Ranking and selection |
| --- | --- |
| Dense only | Chroma similarity order only. |
| BM25 only | Keyword order only, with no query embedding. |
| Hybrid with RRF | Fuse both top-10 lists and take the leading candidates. |
| Hybrid with evidence quality filtering | Apply relevance, duplicate, freshness, authority and complementary coverage checks after RRF. |

Use the D1–D10 checks above before comparing rankings. Use pytest with
synthetic fixtures and mocked providers to check unchanged refreshes,
confirmed deletions, failed publication, citation mismatches, injection,
timeouts and log redaction. Review the following distinctions against the
frozen sources, including follow-ups where clarification is needed.

| Challenge | Representative questions | Distinction to verify |
| --- | --- | --- |
| R1 | Q01–Q03 | Separate signature rejection from cookie loss after callback acceptance. |
| R2 | Q14 | Distinguish staging allocation failure from transport loss using a local control. |
| R3 | Q09–Q10 | Separate search indexing from alert delivery despite the shared 429 suffix. |
| R4 | Q12–Q13 | Combine lease observations with release authority and restore tests. Use history only when relevant. |
| R5 | Q20–Q21 | Select intake, paired capture or approved recovery at the requested level of detail. |
| R6 | Q19 | Check name resolution before diagnosing the missing callback. |
| R7 | Q18, Q23 | Distinguish renewal waits from posting locks and export errors. |
| R8 | Q04–Q05, Q17 | Separate resolved cases from pending work. Do not credit CSV-only claims as document evidence. |
| R9 | Q07, Q15–Q16, Q21–Q22, Q24 | Respect supersession, distinguish draft gaps from authority and abstain on missing facts. |

### Scoring and targets

Map each answer to required evidence groups before scoring. Either RB-QD Q2
or TG-QD Q2 satisfies Q06 once. Q12 needs both the worksheet observations and
runbook controls. Q20 needs paired measurements and authorised recovery.
A second copy cannot fill a missing group. For Q21 score the evidence of
missing readings and the decision to withhold a change. For Q22 there is no
authoritative answer passage. Exclude empty relevance sets from retrieval
averages and score correct abstention separately.

| Measure | How to interpret it |
| --- | --- |
| Precision@k | Fraction of the first k positions providing relevant evidence. Give repeated copies no additional credit. |
| Recall@k | Required evidence groups covered in the first k divided by all required groups. |
| MRR | Mean reciprocal rank of the first relevant result, with zero for a miss. Pair with recall to expose missing complementary sources. |
| Faithfulness | Supported factual claims divided by all evaluated factual claims across answers. Target at least 95%. Do not treat empty answers as perfect support. |
| Correctness | Review the answer against the expected outcome, including stop conditions, uncertainty, clarification and abstention. |
| Citation accuracy | Fraction of claim–citation pairs whose cited section exists in context and supports the claim. Flag uncited factual claims separately. |
| Latency | Report per-configuration p95 from submission through display, including retrieval, generation and validation. Provisional target at most 10 seconds. Report failures alongside timings. |
| Cost and freshness | Report tokens and spend by stage against $10 total. Compare source change to publication against 24 hours while scheduling operates. |

These definitions express targets. Historical faithfulness scoring used
citation-delimited assertion blocks and excluded clarifications and source-only
displays. The frozen run supported 13/14 blocks overall and 3/4 generated
blocks. Its 4.12 s service p95 excludes fresh embeddings and UI rendering.

## Scope and trade-offs

A single collection and local BM25 rebuild simplify consistency for the initial
15 documents at the expense of rebuilding keyword statistics after changes.
Section boundaries preserve provenance but may require multiple passages
to answer one question. The context cap controls cost and can leave
decisive evidence outside the prompt or the source-only display.

Direct structured CSV retrieval, Langfuse and the ChromaDB Inspector remain
deferred. Any structured lookup stays separate from the index
and evaluation and respects Week 1 privacy and filter rules. Source adapters
and isolated services leave room for future enterprise connectors and agentic
AI. GraphRAG, Agentic RAG, enterprise authentication, semantic caching, live
enterprise API connectors and advanced reranking are outside Week 2.
