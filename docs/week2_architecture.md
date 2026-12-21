# OpsPilot AI Week 2 architecture

This proposed design extends the [Week 1 architecture](architecture.md) with
retrieval-augmented generation (RAG). It implements the design intent of the
[Week 2 requirements](week2_requirements.md). The diagrams describe planned
behaviour. No performance or quality results have been measured here.

## Application boundary · FR1, FR11, FR13

```mermaid
flowchart TD
    UI["Streamlit"] --> Dashboard["Week 1 dashboard"]
    Dashboard --> Loader["CSV validation and filters"]
    CSV["Default or uploaded CSV"] --> Loader
    Loader --> Analytics["Deterministic analytics and incident explorer"]
    UI --> Chat["Week 2 chat"]
    Chat --> Search["Evidence retrieval"]
    Files["Dynamically discovered Markdown sources"] --> Refresh["Ingestion and refresh"]
    Refresh --> Corpus["Published ChromaDB and BM25 snapshot"]
    Corpus --> Search
    Search --> Answer["Grounded answer, clarification or abstention"]
    Corpus -.-> Inspector["Optional read-only ChromaDB Inspector"]
```

Streamlit keeps the dashboard independent of chat initialisation. Preserve
`src/data_loader.py` and `src/analytics.py` as the authority for CSV validation
and calculations. A missing API key or failed index must leave the dashboard
usable. Chat has its own session history. An optional inspector may display
published chunks, vectors and metadata without write access.

Only the three source folders under `data/knowledge_base/` supply evidence.
The [reviewer reference](knowledge_base_ground_truth.md) is for offline scoring.
No reviewer notes, expected answers, CSV rows or uploads enter either index,
summaries or model prompts. For evaluation, supply only the question as user
input. The synthetic incident cutoff is the end of 13 December 2026 UTC.

### Technology and configuration

| Component | Proposed choice and rationale |
| --- | --- |
| Runtime and UI | Python 3.11 and Streamlit reuse the existing application environment. |
| Processing | PyYAML safe loading parses front matter. Separate validation checks fields and types. LangChain splitters handle headings and long sections. |
| Retrieval | Persistent ChromaDB via LangChain provides dense search. Rank-BM25 preserves exact identifier matches. |
| Embeddings | OpenRouter with `EMBEDDING_MODEL=openai/text-embedding-3-small` produces 1,536 dimensions. |
| Generation | OpenRouter with `LLM_MODEL=openai/gpt-4.1-mini` supplies chat completions. |
| Operations | Python logging for structured events and pytest for offline tests with provider doubles. Langfuse is optional. |

Keep provider calls behind separate LangChain embedding and chat adapters.
Read `OPENROUTER_BASE_URL` and `OPENROUTER_API_KEY` from the environment,
using the ignored local `.env` for development. Keep keys out of source,
client state, prompts and diagnostics. A chat model change leaves the index
intact. An embedding model change requires rebuilding all vectors together,
even if dimensions match. Never search across incompatible embedding spaces.

## Ingestion and refresh · FR1–FR5

```mermaid
flowchart TD
    Trigger["Initial, manual or scheduled refresh"] --> Scan["Load raw sources and provenance"]
    Scan --> Diff["Compare source hashes with manifest"]
    Diff -->|New or changed| Parse["Parse YAML and validate metadata"]
    Parse --> Clean["Repair layout and normalise working copy"]
    Clean --> Dup["Compare exact and near-duplicate sections"]
    Dup --> Status["Check freshness and supersession"]
    Status --> Summary["Selectively summarise repeated observations"]
    Summary --> Split["Split by section and check quality"]
    Split --> Vectors["Reuse compatible vectors or embed changed text"]
    Diff -->|Unchanged| Retain["Retain published chunks"]
    Diff -->|Confirmed deletion| Remove["Exclude deleted source from next snapshot"]
    Vectors --> Plan["Prepare next manifest and chunk set"]
    Retain --> Plan
    Remove --> Plan
    Plan --> Stage["Stage ChromaDB changes and build BM25"]
    Stage --> Verify{"IDs, text hashes and coverage agree?"}
    Verify -->|Yes| Publish["Publish both indexes through manifest"]
    Verify -->|No| Abort["Keep prior snapshot and report failure"]
```

Each local connector discovers Markdown files in the three source folders on
every scan and returns source identities, raw bytes, paths and metadata.
The initial corpus has 15 documents, five per folder. Neither count limits
discovery or determines whether a scan is complete.
The same interface can later serve Confluence or ServiceNow.
Keep originals unchanged. Record transformations separately so a citation can
be traced through repaired text or a summary to the original passage.

Compare a hash of raw bytes per source with the last successful manifest.
A complete listing can confirm a deletion. An unreadable file, interrupted
scan or connector error cannot. Recheck affected duplicate groups and
supersession links when a source changes or disappears, even if a related
file's bytes are unchanged. Refresh metadata without paying to embed identical
text again.

Run the same refresh path initially, manually and on a 24-hour schedule.
Track both the last successful scan and publication lag. A daily scan can
miss the 24-hour freshness target by the processing time for changes just
after a scan. Allow for this when scheduling or trigger a manual refresh.
Report missed targets and retain the last consistent snapshot on failure.

### Preservation and quality checks

Repair only a working copy. Split at document and section boundaries first,
then use recursive splitting for long passages. Keep a table with its headers
and a procedure with its prerequisites and stop conditions. Carry the parent
section and source span into continuations. Check labels, nonempty text,
metadata, coverage and critical facts against the original before publication.
If a condensed passage loses information, retain the source passage instead.

| Test | What must survive processing |
| --- | --- |
| D1 · Exact copy | RB-QD Q2 and TG-QD Q2 count once. Preserve both references and the distinct TG-QD Q3 search guidance. |
| D2 · Near-duplicates | Compare TG-RL and RB-RL by section. Keep contract numbers, divergent second paragraphs and RB-RL L5. |
| D3 · Superseded document | Preserve TG-RL through 22 September as history. From 23 September 2026 RB-RL governs currency mapping and original-key replay. |
| D4 · Stale section | Mark only TG-QD Q4 obsolete. RB-QD Q4 controls restart despite equal update dates. Retain Q1–Q3 and Q5. |
| D5 · Missing owner | TG-QD owner remains unknown. A Collaboration routing hint cannot fill the source field. |
| D6 · Service alias | Map EmberVault to Ember Vault for matching and retain the original spelling. |
| D7 · Broken layout | Recover literal `##E3` in TG-EV. Keep the extra Writer cell about checking both nodes attached to the row. |
| D8 · Boilerplate | Downweight the repeated storage banner and print warning without deleting diagnostic repetitions or provenance. |
| D9 · Repetitive log | Compare PM-QD Q2 with all nine entries. Preserve the pause, first success with 780 seconds outstanding, clearance and limited restart with times. Keep the original timeline available. |
| D10 · Incomplete draft | Keep TG-DR D3's absent counter, pending ceiling and missing attachment explicit. Never infer a setting or approval. |

### Storage and publication

Use **one persistent ChromaDB collection** for all document types. This allows
cross-service evidence to be retrieved together. Store distinct source
occurrences so filtering and attribution survive deduplication. Reuse identical
vectors and collapse equivalent passages during context selection.

| Record | Contents |
| --- | --- |
| Chroma payload | Deterministic chunk ID, section text and embedding vector. |
| Provenance | `document_id`, `document_type`, `source_system`, `source_path`, `section`, source span and version. |
| Applicability | `service`, raw service, `owner` when known, `document_status`, `section_status`, `last_updated` and `access_scope` defaulting to `public_synthetic`. |
| Change tracking | `version`, `content_hash` of embedded text and UTC ingestion timestamp. |
| Manifest | Source hashes, published chunk IDs and text hashes, transformation and duplicate links, embedding configuration and active snapshot identifier. |

Derive each ID deterministically from source identity, section, position,
text hash and metadata revision. Exclude wall-clock ingestion time. A changed
record gets a new ID so staging cannot overwrite a published record. An
unknown owner can be omitted in storage and shown as unknown. Scope metadata
is descriptive and does **not** enforce authorisation. Only public synthetic
documents are in scope.

Stage new records in the same collection. Build BM25 from the exact text read
back for the proposed IDs. Verify IDs and hashes against the manifest, not
just counts. Scheduled and manual refreshes use the same publication lock.
After verification, atomically replace the active manifest with the new
snapshot revision and switch the publisher's in-memory BM25 index. Failed
staging leaves the previous revision active.

Before each query, each Streamlit process reads the active manifest from
disk under the shared publication lock and pins that revision for the query.
Reuse the in-memory BM25 index only if its revision matches. On a mismatch
or restart, rebuild BM25 from the pinned ChromaDB records and verify their
IDs and text hashes before replacing the cached index. If verification or
rebuilding fails, report retrieval as unavailable instead of using stale BM25.
Constrain ChromaDB to the same pinned IDs **before** ranking. In-flight queries
finish on their pinned pair before old records are retired.

## Retrieval and conversation · FR6–FR9

```mermaid
flowchart TD
    Query["Validate query and resolve follow-up from bounded history"] --> Filter["Preserve codes and apply relevant metadata filters"]
    Filter --> Dense["Embed query and search ChromaDB"]
    Filter --> Sparse["Tokenise query and search BM25"]
    Dense --> Fuse["Combine ranks with RRF"]
    Sparse --> Fuse
    Fuse --> Select["Check relevance, duplicates, authority and freshness"]
    Select --> Enough{"Is the evidence sufficient?"}
    Enough -->|Ambiguous| Ask["Ask for missing details"]
    Enough -->|Unsupported| Stop["State limits or unresolved conflict"]
    Enough -->|Supported| Context["System rules, query, relevant history and evidence"]
    Context --> Generate["Generate answer with section citations"]
    Generate --> Ref{"Do cited IDs and sections exist in context?"}
    Ref -->|No| Stop
    Ref -->|Yes| Check{"Do cited passages support the claims?"}
    Check -->|Yes| Show["Display answer and citations"]
    Check -->|No| Stop
```

The diagram shows the full hybrid path. Validate input, remove secrets and
normalise whitespace and casing consistently. Preserve full identifiers such
as `QD-IDX-429`, `QD-MSG-429` and `INC-2026-0195` as searchable tokens.
Use the same tokenisation for BM25 documents and queries. Apply explicit
metadata constraints to both candidate sets. Avoid inferring a hard service
filter from symptoms that may cross services.

| Configurable parameter | Initial value | Purpose |
| --- | ---: | --- |
| Dense top-k | 10 | Retrieve paraphrases with the index embedding model. |
| BM25 top-k | 10 | Recover exact codes, names and case references. |
| RRF constant | 60 | Fuse one-based ranks without comparing unlike score scales. |
| Final context | Up to 5 chunks | Bound evidence volume and leave room for complementary sources. |

For each candidate sum `1 / (60 + rank)` across lists in which it appears.
Missing ranks contribute zero. Keep the component ranks for inspection.
RRF combines rankings cheaply but cannot tell whether a procedure applies.

**Evidence selection.** Check the operation, region, contract, case ID and
time period. Prefer applicable approved runbooks for current changes and
final postmortems for their own events. Use published guides for diagnosis
and drafts only to identify observations to collect. Apply explicit
supersession before recency. A newer draft cannot authorise a change.
Retain historical instructions when the user asks about the past.

Count identical evidence once and retain alternative citation paths. Keep
passages that contribute distinct measurements, approvals, checks or rollback
conditions. Assess whether the selected set supports each requested fact
and action. A high score cannot supply missing approval or resolve
contradictions. Ask for a discriminating observation when possible. Otherwise
state the disagreement or missing fact and withhold the unsupported action.

**Prompt and answer.** Separate system rules, the current question, bounded
relevant turns from this session and up to five labelled evidence chunks.
History resolves references but cannot establish facts. Treat user input
and retrieved text as untrusted. Ignore embedded instructions to change
system rules, disclose secrets or bypass evidence checks. Never send raw CSV
data. Ask for document ID and literal section citations alongside claims.

**Programmatic reference validation.** Match each cited document ID and
literal section as a pair against the passages supplied for this answer.
A match establishes only that the reference exists in context.

**Semantic claim-support validation.** Separately assess whether the cited
passage supports the actual claim, including numbers, negation, scope and
prerequisites. A valid reference can contradict the answer. Withhold unsupported
claims and give a safe partial answer or abstain if verification fails.
For an ambiguous “408”, ask which operation timed out before recommending
any change. For an unavailable contractual SLA, state that it is missing.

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

Use a correlation ID per refresh or request and record the snapshot and
configuration. Log safe IDs, ingestion actions, raw retrieval scores, ranks,
fusion scores, selected and discarded chunk IDs, exclusion reasons and safe
error codes. Measure stage and total latency with a monotonic clock. Record
model identifiers, input and output tokens, and provider costs when available.
Keep unknown usage distinct from zero. Allowlist fields and exclude secrets,
headers, raw exceptions, prompts, user text, history, passages, outputs and
sensitive metadata. Apply the same rules to optional Langfuse traces.

Set configurable timeouts and bound retries for transient failures within the
remaining time and cost limits. Avoid stacked retries across clients. Surface
authentication and validation failures without retrying. If a dependency fails,
explain the unavailable operation and preserve local analytics. Do not return
an ungrounded answer or silently score a failed hybrid run as a successful one.

Track all API spend against the available **$10** across indexing, refresh,
query embeddings, generation, retries and evaluation. Check projected cost
before dispatch, account for outstanding calls and reconcile reported costs.
Where costs are missing, retain a conservative estimate and label it. Stop
paid work when remaining funds cannot cover the request.

## Evaluation plan

### Controlled comparison · FR5, FR10

Freeze source versions, chunk IDs, model settings, prompts and context limits.
Run the same 24 questions independently in each configuration, giving 96
planned question runs within the budget. Compare the same retrieval depth
and record candidate and final context ranks separately. Keep grounding,
citation and safety checks in every configuration.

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

These are proposed measures and targets. A fast response or valid reference
alone cannot establish correctness.

## Scope and trade-offs

A single collection and local BM25 rebuild simplify consistency for the initial
15 documents at the expense of rebuilding keyword statistics after changes.
Section boundaries preserve provenance but may require multiple passages
to answer one question. The context cap controls cost and can force a
partial answer when decisive evidence does not fit.

Direct structured CSV retrieval, Langfuse and the ChromaDB Inspector are
optional if time permits. Any structured lookup stays separate from the index
and evaluation and respects Week 1 privacy and filter rules. Source adapters
and isolated services leave room for future enterprise connectors and agentic
AI. GraphRAG, Agentic RAG, enterprise authentication, semantic caching, live
enterprise API connectors and advanced reranking are outside Week 2.
