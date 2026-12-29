# Week 3 read-only tool contracts

[build_tools()](../../src/agent_tools.py) returns four LangChain StructuredTool
instances. The trusted host sets the knowledge index, retrieval mode and
synthetic-data permission. Model arguments cannot override them. Standalone
incident tools are local. The investigation graph always needs consent for
its model calls, even when retrieval uses BM25.

| Tool | Typed inputs | Returned evidence |
| --- | --- | --- |
| `get_incident` | Required `incident_id` in INC-YYYY-NNNN format | Synthetic ID, title, service, category, severity, status, team and creation/resolution timestamps. No description, root cause or resolution notes. |
| `search_similar_incidents` | Service or symptoms (up to 240 characters), optional filters and limit 1–10, default 5 | Bounded incident summaries, total matches and a causal limitation. Token overlap against title and description, then newest creation time and ID. |
| `get_incident_analytics` | Optional filters | Week 1 KPIs, daily counts, severity, service and recurrence aggregates. Graph adds an analytics reference tied to the call ID. |
| `search_knowledge_base` | Synthetic query up to 2,000 characters, optional service, document ID and document type | Ranked passages, stable evidence IDs, literal citations, alternative references, source metadata, revision, scan health, flags, correlation ID and latency. |

The graph checks lookup IDs against screened user turns, including clarification
replies. A successful historical search can also supply an ID when the record
and evidence IDs agree and the search service (or symptoms for a symptom-only
search) appears in user input. This conservative scope check may require
clarification for paraphrases. Model-generated arguments, arbitrary passage
text, empty lookups and provider call IDs cannot establish incident identity.

Incident filters are exact service, severity, status and assigned team, plus
inclusive UTC creation dates (`start_date`, `end_date`). Use ISO dates.
The source and snapshot accompany results. Historical search covers the
bundled snapshot and may include the target itself, later incidents or open
cases unless filtered. Check timestamps and identity before comparing records.
Matching symptoms are not proof of a shared cause.

Knowledge search uses [retrieve()](../../src/retrieval.py), never chat generation.
Quality mode uses dense and BM25 depth 10, RRF constant 60 and up to five
selected chunks. Eligibility, authorisation, duplicate handling and embedding
spend remain in the existing retrieval path. The tool checks revision again
when reading scan health. See [Week 2 architecture](../week2_architecture.md).

## Result boundary

- `ok` indicates returned evidence. `empty` is a valid selection without matches.
  `error` carries a fixed code. Raw exceptions are withheld.
- Responses are JSON-compatible and limited to 24,000 UTF-8 bytes per tool.
  Oversized results fail intact to avoid cutting off a condition or warning.
- The graph labels each step as incident fact, computed analytics, historical
  similarity or knowledge. Knowledge text is for model inspection only.
  Final findings retain citation metadata without operational instructions.
- Only use trusted bundled synthetic data. No submitted upload, path, raw CSV
  record, credential or evaluation answer is an authorised tool input.

[Step 4 tests](../../tests/test_agent_tools.py) exercise the standalone contracts.
[Step 5 tests](../../tests/test_investigation.py) exercise the graph and native
message pairing with mocked providers.

## Terminal control

The [adapter](../../src/agent_model.py) advertises `finish_investigation`
alongside the four tools while both execution and decision budgets allow.
When only one decision or zero investigation executions remain, the control
is the sole advertised function. Its native function definition derives from
`Finish`. It never enters the executable registry returned by `build_tools()`.
The [graph](../../src/investigation.py) routes this signal to final validation
without executing an external action. A clarification can pause for fresh
user input and consent. A supported escalation pauses for a separate
[host-only decision](week3_security.md). See [checkpointing](week3_architecture.md#sqlite-checkpointing-and-clarification).

| Required outcome | Allowed arguments and effect |
| --- | --- |
| `completed` | Outcome only. The host must confirm the evidence prerequisites. |
| `clarification_required` | Include `need` equal to `incident`, `service` or `symptoms`. |
| `insufficient_evidence` | Outcome only. Preserve earlier validated findings. |
| `escalation_recommended` | The host requires a direct user escalation request and matching incident or service evidence before proposing review. The model cannot approve or write a ticket. |

Extra fields, null targets, duplicate keys, repeated IDs and mixed calls
are rejected. Only the host can report `controlled_failure`. A terminal
decision consumes model, time, token and spending allowances. It creates
no evidence and does not consume an investigation execution slot.
