# Week 3 architecture through Step 9

Start with [investigate()](../../src/investigation.py). Continue an authorised
clarification with `resume_investigation()`. Only the trusted host can submit
a human ticket decision via `decide_escalation()`.
Week 1 analytics and Week 2 chat continue to run independently. The dedicated
[Incident Investigation tab](../../src/investigation_ui.py) hosts the graph.

## Implemented components

```mermaid
flowchart TD
    Host["Trusted Streamlit session or Python caller"] --> Gate["Consent, input screening and host limits"]
    Gate --> Graph["LangGraph investigation thread"]
    Graph <--> Store["Private SQLite checkpoints and one-time claims"]
    Graph --> Adapter["AgentModel native tool protocol"]
    Adapter --> Router["OpenRouter GPT-4.1-mini"]
    Adapter --> Spend["Shared local spend ledger"]
    Graph --> Tools["Four validated LangChain tools"]
    Tools --> CSV["Bundled synthetic incidents and deterministic analytics"]
    Tools --> KB["Week 2 retrieve and revision checks"]
    KB --> Index["Published ChromaDB and BM25"]
    KB -->|Dense or hybrid| Embed["Screened query embedding"]
    Embed --> Spend
    Graph --> Output["Local structured findings and disposition"]
    Host --> Review["Explicit local review of an exact proposal"]
    Review --> Store
    Store -->|Committed decision receipt| Graph
```

[AgentModel](../../src/agent_model.py) composes the existing ChatModel settings,
validation, usage type and token estimator. HTTPX sends native tools generated
from four LangChain schemas and a terminal definition derived from `Finish`. The Week 2 JSON-only completion path expects a stop
response and cannot handle native tool calls. Keeping a separate protocol
preserves that path but requires both implementations to maintain consistent
pricing and retry rules.

## Agent execution

```mermaid
flowchart TD
    Start["Screened synthetic question"] --> Identity{"Single-incident status missing its ID?"}
    Identity -->|Yes| Pause
    Identity -->|No| Menu{"Final slot or no investigation calls left?"}
    Menu -->|Yes| Restricted["Advertise finish only"]
    Menu -->|No| Full["Advertise four tools and finish"]
    Restricted --> Agent["Check limits and request one decision"]
    Full --> Agent
    Agent --> Choice{"Valid decision?"}
    Choice -->|No or provider failure| Fail["controlled_failure"]
    Choice -->|One tool call| Validate{"Known tool, valid arguments, new ID and allowance?"}
    Validate -->|No| Fail
    Validate -->|Unsupported lookup ID| Pause
    Validate -->|Grounded lookup or other investigation tool| Execute["Invoke read-only tool"]
    Validate -->|Terminal control| Finish["Validate finish_investigation locally"]
    Finish -->|Invalid or expired| Fail
    Execute --> Result{"Result safe, evidence valid and revision consistent?"}
    Result -->|No| Fail
    Result -->|Yes, including empty| Update["Append paired assistant and tool messages and record provenance"]
    Update -->|Empty lookup, no other requested IDs| Missing
    Update -->|Otherwise| Menu
    Finish -->|Clarification with decisions remaining| Pause["Checkpoint and interrupt"]
    Pause --> Resume["Fresh consent, screened reply and one-time claim"]
    Resume -->|Valid| Identity
    Resume -->|Invalid| Fail
    Finish -->|Requested and evidenced escalation| Review["Persist proposal and interrupt for review"]
    Review --> Host{"Host review outcome?"}
    Host -->|Approved and ticket saved| Created["ticket_created"]
    Host -->|Rejected| Rejected["escalation_rejected"]
    Host -->|Invalid review or storage failure| Fail
    Finish -->|Other valid decisions| Done{"Requested completion without sufficient evidence?"}
    Done -->|Yes| Missing["Insufficient evidence"]
    Done -->|No| Final["Completed, clarification or insufficient evidence"]
```

The agent node can request a missing incident ID locally. Otherwise the model selects a tool or finishes. The execution node rechecks
the Pydantic schema and calls the host registry. Sequential dispatch simplifies
ID matching, accounting and validation. It costs an extra round trip for each
additional tool. Tool errors stop the run. An empty incident lookup stops with
`incident_not_found` unless another explicitly requested ID remains to
check. Other empty searches allow another decision.

For clear singular status requests lacking an ID, the graph pauses locally
before a model decision. A proposed lookup without [ID provenance](week3_tools.md)
also routes to the incident clarification interrupt before tool dispatch.
A local pause consumes no model slot. An unsupported model selection still
counts against the decision budget. Resuming requires the original thread,
a fresh one-time capability and renewed consent.

The terminal call routes to `validate_finish`. Clarification requires a remaining
model slot. A supported escalation pauses even when all model slots have
been used. Other dispositions end the thread.
Completion requires a successful nonempty result. Each explicit incident ID
in the question must have its own matching lookup. Missing matches produce
`missing_incident_evidence`. Successful knowledge results with stale or
unknown freshness, possible conflicts, missing information, ambiguous or
missing identifiers, or missing authority block completion with
`knowledge_unverified`. These checks are conservative and cannot establish
general semantic relevance or a root cause. Prior validated findings remain
available even when completion is withheld.

## Budget-aware selection

The [Step 5 native run](week3_prompts.md#native-finish-smoke-test) exposed all
five functions on both turns. The second selection requested analytics even
though the single execution was spent. A guard stopped it. Step 6 computes
the menu before each decision, including resumed decisions. On the last
slot or after the execution quota is spent the adapter receives an empty
investigation registry and advertises only `finish_investigation`. Every
disposition remains available. Local schema, routing and execution checks
reject attempts to bypass the menu. No evidence is created by finishing.
The exact menu restriction was checked offline. Later [live runs](week3_evaluation_and_learnings.md)
confirmed native terminal validation. The trace records the selected function
without recording the entire offered menu.

## SQLite checkpointing and clarification

The [store](../../src/investigation_store.py) opens a synchronous LangGraph
`SqliteSaver` per invocation. The default file is
`data/private/week3/investigations.sqlite` outside the index tree. The shared
spend ledger stays in the index directory. Tests substitute temporary directories. Git ignores the file
and its WAL and shared-memory sidecars. New databases use owner-only access.
SQLite is local and unencrypted. Only trusted synthetic inputs are permitted.

1. `investigate(question, authorised_synthetic=True)` starts a random thread
   after the host has obtained consent. Each segment has a new correlation
   ID. Clients, consent, keys and raw rejected responses are excluded from
   checkpoints. Synchronous writes persist screened conversation and paired
   tool messages, accepted calls, approved evidence, history, disposition,
   retrieval mode, limits, active elapsed time, iterations, remaining token
   allowance and content-free chat attempt records.
2. A clarification with a remaining decision reaches a dedicated
   `interrupt()` node. The result carries `thread_id` and a one-time
   `resume_token`. The review ticket includes the investigation reference.
   Never display, log, commit or send the token to a model. Retain it separately in trusted host memory or a
   protected secret store across restarts. Only its digest is stored in
   SQLite. A clarification on the last slot ends without a token.
3. On new consent call `resume_investigation(thread_id, clarification,
   resume_token=token, authorised_synthetic=True)` against the same private
   store. The host screens the reply before accepting the claim. A single
   conditional SQLite deletion binds the claim to the exact thread and paused
   checkpoint. Wrong, stale or concurrent submissions cannot start a second
   continuation. Missing consent or rejected
   input before claim consumption leaves the database claim intact. The UI
   drops its local token on submission, so a rejected reply can require a
   fresh investigation.
4. The new graph restores the original settings, active-time and token
   counters, and prior usage. `Command(resume=...)` restarts only the
   side-effect-free clarification node. Explicit incident IDs from all user
   turns remain subject to the evidence checks. The graph rejects reused call
   IDs and identical validated tool requests even with a fresh ID. A later
   pause issues a new capability.
5. Checkpoint errors fail closed. The claim is consumed **before** new paid
   work. A crash or write failure after that point can strand the thread.
   There is no automatic retry of uncertain external work, arbitrary recovery
   from an intermediate checkpoint or cross-device identity system.

Tool results remain untrusted. Local findings omit knowledge passage text,
while the private checkpoint retains screened passages for model context.
No Week 2 generation or verification request is made. External tracing is disabled. The local trace remains available.
There is no automated retention or deletion policy yet.

## Human review and simulated escalation

The [proposal builder](../../src/escalation.py) requires the latest user
turn to explicitly request escalation of one exact target. The native
disposition alone cannot trigger review. A single incident lookup supplies
ID, service, severity, status and snapshot. An explicit incident ID must match.
A single service-filtered analytics result can support a service proposal
when the question names the service. Its evidence includes filters and count.
Severity is the selected severity or `unknown` for an unrestricted cohort.
The review reason describes the recorded status or service volume. It does
not infer a root cause, urgency or remediation. Ambiguous scope, similarity
alone or missing evidence yields `insufficient_evidence` with
`escalation_not_justified`.

```mermaid
flowchart TD
    Recommend["Escalation recommendation"] --> Evidence{"Explicit request and one supported scope?"}
    Evidence -->|No| Advisory["Insufficient evidence, no proposal"]
    Evidence -->|Yes| Pause["Checkpoint proposed ticket and interrupt"]
    Pause --> Validate{"Host choice, thread, checkpoint, token and payload valid?"}
    Validate -->|No| Deny["Refuse without consuming the valid claim"]
    Validate -->|Yes| Claim["Consume one-time claim in SQLite transaction"]
    Claim -->|Reject| Reject["Record rejection without a ticket"]
    Claim -->|Approve| Insert["Insert at most one simulated ticket"]
    Insert -->|Success| Commit["Commit decision and local ticket outcome"]
    Insert -->|Insert failure| Failure["Roll back insert and record failure if possible"]
    Failure --> Commit
    Reject --> Commit
    Commit -->|Success| Resume["Resume approval node with receipt and end"]
    Commit -->|Transaction failure| Rollback["Roll back claim and any provisional ticket"]
```

The approval node contains no write before or after its interrupt. The
host commits a local decision before supplying its receipt via
`Command(resume=...)`. This separates ticket creation from node replay.
The graph records `history`, `proposed_ticket` and `ticket_id`. Public outcomes
include `awaiting_approval`, `ticket_created`, `escalation_rejected` and
`controlled_failure`. A human decision needs neither model consent nor
additional model calls. See [security and transaction boundaries](week3_security.md).

## Final-response diagnostics

The [original live run](week3_prompts.md#live-smoke-test) reached the second
HTTP response. Reported usage and cost were decoded. Its attempt event was
`invalid_response`, so the failure occurred inside the adapter before the
graph could evaluate a final disposition. This rules out the graph's
`no_evidence` branch as the source of that code. The raw response was not
retained. Its exact finish reason, content and schema violation remain unknown.

The [controlled repeat](week3_prompts.md#controlled-live-repeat) returned
`final_json_invalid` at assistant-content decoding. The graph retained the
verified lookup as `tool_evidence_only` and withheld completion.

The [native finish run](week3_prompts.md#native-finish-smoke-test) showed
that required tool choice leaves the choice of function to the model.
Both calls parsed successfully. The test guard stopped a second investigation
request before dispatch. The terminal validation node was never reached.

**Confirmed offline.** A length-limited reply, fenced JSON and a valid JSON
object with an extra field previously collapsed to the same diagnostic.
The prompt requested a clarification target, but the schema accepted a
missing target or one attached to completion. The graph silently supplied
“symptoms” when one was absent. The current contract uses native arguments only.
Pydantic requires a valid target exclusively for clarification. Assistant
prose is never parsed, extracted or repaired. The historical
`final_json_invalid` code referred to assistant text. In the current
protocol it applies only to the terminal function argument string.

| Stage | Check and safe diagnostic |
| --- | --- |
| HTTP body | Decode the outer JSON with duplicate-key rejection. A malformed success body returns `response_json_invalid`. |
| Envelope | Verify model, single choice, assistant role and refusal state. Codes include `response_model_mismatch`, `response_envelope_invalid` and `response_refused`. |
| Termination | Require exactly one native function request. Plain stop replies fail with `native_call_required`. Report `finish_reason_length`, `finish_reason_invalid` or `finish_reason_mismatch` for truncation, unknown reasons or mixed protocols. |
| Terminal arguments | Require one complete JSON object with unique keys. Report `final_arguments_missing` or `final_json_invalid`. |
| Disposition | Reject extra keys, absent outcomes, invalid clarification targets and other schema failures as `final_fields_extra`, `final_outcome_missing`, `final_need_invalid` or `final_schema_invalid`. |
| Graph evidence | Before storing successful results check provenance and nonempty evidence, including exact lookup ID. Invalid results produce `evidence_invalid` or `evidence_id_mismatch`. A valid completion request with no successful results becomes insufficient evidence with `no_evidence`. |

Adapter codes appear in attempt telemetry and the graph reason. Graph-only
failures do not reclassify a successful HTTP decision. Diagnostics never
include provider prose, rejected field names or exception text.

**Evidence on failure.** Previously recorded steps already survived a normal
adapter rejection. The public result now distinguishes `tool_evidence_only`
from `completed_with_evidence` and `none`. On a failed final decision,
inspect `steps` for prior validated tool results and their source, snapshot
or citation metadata. The outcome remains `controlled_failure`. This is
structural and provenance validation, not proof of semantic relevance.
No rejected model answer or knowledge procedure is displayed.

## Defaults and trade-offs

| Control | Behaviour |
| --- | --- |
| Logical limits | Six cumulative model decisions including clarification and finish, and five investigation executions. Retries count as separate physical attempts. |
| Time | 60 cumulative active seconds excluding time awaiting the user, checked around steps, lock waits and retries. HTTP timeouts are capped by remaining time when configured. Synchronous tools, filesystem locks and in-flight I/O can overrun the deadline. |
| Tokens | 96,000 conservative units per thread. Each chat attempt includes the serialised transcript, tool schemas, framing and up to 512 output tokens. Dense queries reserve for all possible embedding attempts. Unused units are not refunded. |
| Cost | Same local `spend.json` and $10 guard as Week 2. Shared index lock precedes exclusive spend lock. Chat reserves $1 per million estimated input tokens and $4 per million permitted output tokens. These are internal ceilings, not quoted prices. |
| Settlement | Each attempt reserves before dispatch. Known costs replace the reservation, unknown charges remain reserved. Excess cost stops dispatch. Independent account use remains invisible. |
| Provider | Allowlisted OpenRouter endpoint and model, 15-second default HTTP operation timeout, one transient retry by default. Transport retries and redirects disabled. |
| Knowledge | Quality mode by default. A changed revision across searches stops the run. Freshness can be stale or unknown. No guarantee of automatic conflict resolution. |

`chat_attempts` reports model usage only. The embedding adapter accounts for
its own requests in the shared ledger. `tokens_reserved` is a conservative
counter rather than provider-reported usage. The shared ledger remains authoritative for USD spend across restarts.

## Step 8 local activity trace

The graph returns a [content-free projection](../../src/investigation_trace.py)
in `result["trace"]`. Its random display ID survives authorised clarification
and approval. Segment correlation IDs continue to identify individual invocations.
Synchronous checkpoints retain prior node events. The host adds the checkpoint
result and outcome when returning a segment. A successful continuation restores
earlier events and records the pause and resume. Invalid claims receive an
independent trace without earlier activity.

The trace includes validated selections, tool status and elapsed milliseconds,
terminal validation, review receipts and physical provider attempts. A local
embedding adapter observes attempts even when retrieval fails. The shared
ledger remains the budget authority. The [security notes](week3_security.md)
define the fields safe for display. Step 8 added no external telemetry.


## Step 9 Streamlit integration

The [app](../../app.py) mounts both assistant tabs before analytics so
an incomplete CSV upload cannot interrupt rendering. Only explicit button
callbacks invoke the investigation host. A new submission calls `investigate`
with fresh consent and receives an isolated thread. A clarification calls
`resume_investigation` on that same thread with renewed consent. Review uses
`decide_escalation` with the exact stored proposal and an explicit choice.

Each accepted submission, review or reset advances a session-local widget
sequence before dispatch. A rerun renders saved projections. Stale callbacks
cannot act on the next proposal. The application displays evidence by source
type, the disposition and a separate activity trace. There is no additional
answer-generation step. See [demo instructions](../../README.md#investigate-a-synthetic-incident).
