# OpsPilot AI Week 2 security review

**20 December 2026 · Local, synthetic-data educational prototype.** The chat
cannot execute operational changes. Keep Streamlit on loopback and use a
trusted, isolated account and synthetic inputs. Do not expose the prototype
or the local database as a network service. Verify advice independently.

## Dependency advisories

The Python 3.11 lockfile audit queried OSV with
`uv --no-cache audit --frozen --python-version 3.11`. It reported eight
advisories in 131 packages. The affected versions match the PyPA advisory
records linked below. The audit exits nonzero. No findings were suppressed.

At review time the [Chroma release list](https://github.com/chroma-core/chroma/releases)
and [orjson release list](https://github.com/ijl/orjson/releases) showed
1.5.9 and 3.13.0 respectively. Neither the advisory records nor the audit
identified a patched upgrade for these installed versions. A last-affected
version is not evidence that a fixed release exists. No dependency or lockfile
change was made for this review.

| Installed package | Advisory | Affected behaviour and applicability |
| --- | --- | --- |
| chromadb 1.5.9 | [PYSEC-2026-311 · CVE-2026-45829](https://osv.dev/vulnerability/PYSEC-2026-311) | Code injection before authentication on a Chroma server. OpsPilot does not launch that API. |
| chromadb 1.5.9 | [PYSEC-2026-3814 · CVE-2026-45833](https://osv.dev/vulnerability/PYSEC-2026-3814) | Authenticated server-side code injection. The app does not accept remote model configurations. |
| chromadb 1.5.9 | [PYSEC-2026-3813 · CVE-2026-45830](https://osv.dev/vulnerability/PYSEC-2026-3813) | Cross-tenant collection access. The demo uses one local collection and provides no tenant isolation. |
| chromadb 1.5.9 | [PYSEC-2026-3815 · CVE-2026-45831](https://osv.dev/vulnerability/PYSEC-2026-3815) | Incorrect resource scoping in SimpleRBAC. The local app does not use this provider. |
| orjson 3.13.0 | [PYSEC-2026-4403 · CVE-2026-111182](https://osv.dev/vulnerability/PYSEC-2026-4403) | Decoding can substitute JSON object keys. Application provider parsing uses HTTPX and standard JSON. No direct application call to orjson.loads was found. |
| orjson 3.13.0 | [PYSEC-2026-4405 · CVE-2026-111189](https://osv.dev/vulnerability/PYSEC-2026-4405) | Decoding a released memoryview can access freed memory. No such input path was identified in application code. |
| orjson 3.13.0 | [PYSEC-2026-4404 · CVE-2026-111186](https://osv.dev/vulnerability/PYSEC-2026-4404) | Heap overflow during compact serialization of mixed string and number sequences. Plotly can invoke the encoder. |
| orjson 3.13.0 | [PYSEC-2026-4406 · CVE-2026-120506](https://osv.dev/vulnerability/PYSEC-2026-4406) | Heap overflow during nested array serialization. An earlier fix in the advisory predates reintroduction. 3.13.0 is affected. |

**Exposure and mitigations.** The [index](../src/knowledge_index.py) opens an
embedded PersistentClient with no collection embedding function. Keep Chroma
local, avoid shared tenants and restrict filesystem access to the project
owner. Public synthetic metadata is descriptive and does not enforce access
control. These constraints reduce exposure to the server advisories.

The dashboard passes figures to Streamlit. Its installed Plotly serializer
uses the automatic engine, which can select orjson. Use only the bundled
synthetic CSVs or independently reviewed synthetic files. Do not process
untrusted uploads. The app's CSV size and schema checks cannot establish
memory safety. Reachability of a vulnerable input shape through the application
has not been established. Transitive use remains possible. The prototype
should stay offline from public users pending reviewed fixes. Recheck OSV and
upstream release notes before changing the lockfile, then repeat the audit
and offline tests. No exploit testing was performed.

## Outbound data and local state

- Only approved synthetic Markdown belongs in the three source folders.
  Ingestion defaults missing scope to public synthetic and rejects explicit
  nonpublic scopes. Review documents before manual or scheduled ingestion.
- The [embedding screen](../src/embeddings.py) checks credential patterns
  and the configured key in source text and front matter. It checks the
  original body for incident headers, rows and delimited tables before
  transformations, then screens every outbound text before starting any batch.
  YAML incident lists and narrative handoffs are legitimate data.
- A block reports `embedding_blocked_credential` or `embedding_blocked_csv`
  and a correlation ID without source text or matched values. It occurs
  before API spending and publication. Remove the unsafe material locally,
  rotate any genuinely exposed credential and rerun manual refresh only
  after review. The last successfully published snapshot remains active.
- Pattern checks can miss unfamiliar formats, encodings or deliberately
  disguised content. They can reject innocent tables. They do not certify
  that a file is synthetic or retroactively remove earlier indexed content.
- The dashboard CSV and uploads stay local. Chat requires explicit consent
  for external processing. The known limitations of generated advice are
  recorded in the [frozen evaluation](week2_frozen_mini_evaluation.md).
- Store credentials only in the environment or an ignored local `.env`.
  Keep `data/private/` out of Git, including the index, ledger, vectors,
  manifests, answers and evaluation checkpoints. The local spending guard
  cannot account for separate deployments or independent account activity.
