# Week 2 ingestion operations

Run these commands from the project root in the existing Python 3.11 environment.
The dashboard is independent of ingestion. Only Markdown under the three
knowledge source directories is eligible. Keep the reviewer reference, CSVs
and uploaded files outside them.

## Commands

| Operation | Command |
| --- | --- |
| Run all offline tests | `.venv/bin/python -m pytest -q` |
| Run ingestion tests alone | `.venv/bin/python -m pytest -q tests/test_knowledge_index.py` |
| Initial load or manual refresh | `.venv/bin/python -m scripts.ingest refresh` |
| Disable retries for a controlled refresh | `.venv/bin/python -m scripts.ingest refresh --retries 0` |
| Inspect the published index locally | `.venv/bin/python -m scripts.ingest inspect` |
| Refresh immediately and then every 24 hours | `.venv/bin/python -m scripts.ingest schedule --hours 24` |
| Allow re-embedding after changing the model | `.venv/bin/python -m scripts.ingest refresh --rebuild` |

The scheduler runs in the foreground until stopped with Ctrl+C. It measures
intervals from the start of each run and attempts another scan at the next
interval after a failure. It installs no background service. An offline host
or long processing time can delay publication. Use a shorter interval or
manual refresh when publication must finish within 24 hours.

## Configuration and charges

Use the ignored project `.env` or process environment. Explicit environment
variables take precedence. Set `OPENROUTER_BASE_URL` to
`https://openrouter.ai/api/v1`, `EMBEDDING_MODEL` to
`openai/text-embedding-3-small` and supply `OPENROUTER_API_KEY` privately.
Inspection and unchanged refreshes need matching model settings but no key.
Ingestion checks for credential patterns in front matter and body and checks the body
for embedded CSV records before cleaning. The adapter screens outbound
texts again before reserving spend. Rejection leaves the prior revision
active. Review original files manually because pattern checks are limited.
The adapter sends only unique missing texts, up to 32 per batch by default.
It validates model identity, input indices and 1,536 finite components per vector and rejects
zero vectors. The default timeout is 30 seconds per HTTP operation. Use
`--timeout` with a positive number of seconds to change it. One retry is
allowed by default for transient failures. Use `--retries 0` through
`--retries 3` to change the bound. A new embedding model requires explicit
rebuild approval through the flag and must produce 1,536 dimensions.
Only the default model currently has a dispatch ceiling. The flag alone
cannot enable a different provider or model.

Review per-attempt outcome, latency, token counts and USD cost on stderr.
Successful commands print an aggregate JSON report on stdout. A null usage
field means the provider did not supply all charges or counts. The local
$10 guard is shared with chat. Embedding allowances use the reviewed
ceilings in `MODEL_USD_PER_MILLION`.
For `openai/text-embedding-3-small` the allowance is $1 per million input
bytes including 32 extra bytes per text. Models without a ceiling cannot
dispatch. Each attempt reserves its allowance and reconciles reported cost.
Unknown charges stay reserved. If a charge exceeds its allowance, dispatch
stops after recording that charge. Check pricing before changing models.
The guard cannot see independent account activity, earlier manual
tests or spend in other directories. Use the provider's account limit for
a shared hard ceiling.

## Local storage and recovery

The Git-ignored directory `data/private/knowledge_index/` contains:

- `chroma/` holds the persistent `knowledge` collection. Each record has a
  model-specific physical ID and a logical chunk ID in metadata. Ordered
  metadata lists are JSON strings. Unknown owners are omitted.
- `manifest.json` records the active revision, publication time, source hashes,
  transformations and links, embedding configuration and per-record checksums.
- `scan.json` records successful scans, including unchanged ones, and the last
  scan-to-publication duration for the active revision. Inspection flags scans
  older than 24 hours. Existing indexes without a scan record report unknown
  freshness until the next successful scan.
- `spend.json` tracks ingestion, query embeddings, generation and verification
  charges, including outstanding reservations. `spend.lock` serialises spending
  by concurrent readers.
- `index.lock` coordinates POSIX readers and writers on the same local filesystem.

An inspection reopens Chroma, builds BM25 from stored text and reports source,
record, unique text and vector counts, dimensions, model, revision and spend.
Check `ids_match` and `metadata_verified`. BM25 is reconstructed in memory
in sorted physical ID order. There is no separately persisted keyword file.

All writers use the same exclusive lock, including during embedding requests.
Refresh rechecks the whole small corpus for cross-document changes but only
stages changed identities. A complete scan with missing files confirms their
removal, including a deliberately emptied corpus. Missing folders, read errors
and invalid documents block publication. Duplicate YAML keys and explicit
scopes other than `public_synthetic` stop the scan before embedding. Only
approved, applicable same-service runbooks can supersede guidance. Effective
dates use the UTC day. Verify the source mount before running.
If a populated collection has lost its manifest, restore the matching
manifest from backup. Even `--rebuild` cannot bypass that check.
A failed staging operation keeps the previous manifest active. If writing
`scan.json` fails after publication, the new revision remains active even
though the command reports an error. Correct the reported problem
and run refresh again. Orphaned staging IDs are excluded by the manifest and
removed on the next successful refresh. Keep the database and manifest together.

Each consumer should enter `with index.reader() as snapshot` for every operation.
Use `snapshot.ids` for both Chroma filtering and BM25 row mapping. Keep database
access inside that context. The shared lock pins the revision until exit.
A new revision invalidates the index instance’s BM25 cache. Never cache a snapshot
outside this context or modify the collection directly.
