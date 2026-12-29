# Week 3 security and privacy

OpsPilot is a local educational prototype for authorised synthetic data.
It cannot page responders, update a real incident or create an external ticket.
A trusted Python host can submit a human decision on one simulated proposal.

## Trust boundaries

- The provider sees screened questions and approved synthetic tool results.
  Existing model allowlisting, consent, redaction, timeout, retry and spending
  controls apply. Never pass uploads, raw CSV rows, secrets or evaluation answers.
  Pattern-based screening cannot identify every disguised secret.
- The model can choose four read-only tools and a disposition control, subject
  to the remaining budget. It cannot provide ticket fields, issue capabilities,
  approve a proposal or invoke SQLite writes. An escalation recommendation is
  never an approval. Instructions in user input or evidence have no authority.
- The trusted host displays the complete `proposed_ticket` separately from
  `resume_token`. Require a deliberate approve or reject choice from the human.
  Do not infer a decision from chat, an LLM response or a default option. Do
  not display or log the complete investigation object, which can contain
  a single-use secret. The review interface displays the exact ticket as literal text.
- This is capability-based local access. The application cannot authenticate
  a human identity or prove who clicked a button. Anyone controlling the
  host process or database is inside the trust boundary. Keep the directory
  and host session private. No multi-user authorisation or token expiry exists.

## Host decision contract

Call [decide_escalation](../../src/investigation.py) only for an
`awaiting_approval` result. Pass its `thread_id`, the original ticket as
`ticket`, the private `resume_token` and an explicit `decision` of
`approve` or `reject`. The directory is a host setting. The decision uses no
model, embedding, incident lookup or external ticketing service.

The graph checks the expected interrupt type and current checkpoint. It
compares the entire submitted ticket with the persisted proposal as canonical
JSON. Field order is immaterial. Changed, missing or extra fields are invalid.
The [store](../../src/investigation_store.py) binds a random capability to
the thread, checkpoint and canonical proposal. Only the digest is stored.
A conditional deletion inside the decision transaction permits one successful
claim. A clarification token cannot approve a ticket. Invalid attempts expose
no stored evidence and do not consume a valid claim.

## Local storage and failure handling

The default Git-ignored database is
`data/private/week3/investigations.sqlite`. It includes LangGraph
checkpoints, pause claims, `simulated_tickets` and `escalation_history`.
Using one database lets SQLite commit the decision, claim consumption and
ticket together. The database and sidecars are unencrypted. New database
files use owner-only permissions. Approved synthetic content and checkpoint
history persist until managed by the local operator.

| Event | Durable effect |
| --- | --- |
| Proposal | The checkpoint retains the evidence, proposal and proposed event. No ticket exists yet. |
| Approve | One ticket per investigation, with a unique local SIM identifier and the original payload. The decision row records the checkpoint, payload digest, decision, outcome, ticket ID and time. |
| Reject | Decision recorded, claim consumed, no ticket insert. A later approval is refused. |
| Ticket insert fails | A savepoint rolls back the insert. If storage remains writable, approval and failure are recorded and the claim is consumed. |
| Decision history cannot commit | SQLite rolls back the entire transaction. No ticket is published. There is no automatic retry. A completely unavailable database cannot record a failure. |
| Graph write fails after decision commit | The SQLite decision remains authoritative. A controlled failure can include an already-created ticket ID and history. Replaying the capability cannot create another ticket. Check the local decision record before interpreting a failure. |

The [offline tests](../../tests/test_escalation.py) use temporary databases
and mocked providers. No real ticket system is involved.

## Step 8 guardrail review

| Boundary | Enforced behaviour | Remaining limitation |
| --- | --- | --- |
| Model and tools | One native call, host-selected allowlist, strict argument schemas, duplicate checks and a closed terminal vocabulary. Only the local host can act on a review. | A valid selection can still be irrelevant. No correctness guarantee follows from a completed disposition. |
| Injection and privacy | Separate trusted instructions from untrusted turns. Reject suspicious user input, native IDs, arguments and evidence before reuse. Incident tools read only allowlisted fields from the bundled snapshot. Knowledge passages require public synthetic access. | Screening is heuristic. Disguised instructions may influence selection. There is no general-purpose personal data detector. |
| Limits | Decision and execution caps, per-attempt token accounting, deadlines and a shared USD ledger. Check remaining time again after retrieval lock waits. A failed chat settlement stops work and leaves the reservation in place. | Synchronous I/O, embedding retries and locks may overrun the active deadline. Local records cannot measure independent account use. |
| Evidence | Check source, snapshot, identities, citations and revision. Withhold completion for missing requested incidents or flagged knowledge. Recheck prior successful knowledge against the active revision and scan health on clarification before another model request. | Snapshot facts are historical. A scan can age or a revision can change after a check. Start a new investigation if saved knowledge is no longer current. |
| Failures | Empty results, rejected decisions, tool errors and checkpoint failures have distinct safe outcomes. Invalid claims expose no earlier trace. SQLite enforces single-use claims and ticket uniqueness. | A failed checkpoint or process exit may leave partial telemetry. A consumed clarification cannot automatically be retried. Inspect committed decision history after a storage fault. |

### Escalation policy

A recommendation requires a validated model disposition, a direct request in
the latest user turn and matching local evidence for that target. Accepted
forms are `Escalate <target>` and `Request escalation for <target>`, optionally
with “please”, an incident or service label, and “for human review”. Use one
exact incident ID or one named service with a matching filtered aggregate.
The request justifies a review only. No severity rule, urgency or root cause
is inferred. Approval still requires a separate single-use host decision.

Routine status checks, hypothetical or conditional language, ambiguous scope
and similarity alone cannot support review. The host returns
`insufficient_evidence` with `escalation_not_justified` and keeps validated
findings available. Conservative matching may decline other legitimate
wording or an earlier request followed by a bare clarification.

### Safe activity display

Render only `result["trace"]` as the activity view. Its opaque trace ID grants
no access. Events include validated tool names, timing, status, fixed errors,
checkpoint transitions and committed approval results. No thread IDs, provider
call IDs, question text, tool arguments, evidence text, model reasoning,
credentials, ticket payloads or capabilities belong in this projection.

Chat and embedding counts include recorded physical attempts and retries.
Token totals sum available reports. Check `missing_token_reports` before
interpreting totals. `reserved_tokens` is a conservative execution debit.
`reserved_usd` sums pre-dispatch ceilings. `reported_usd` sums known charges
and `estimated_usd` sums reservations where provider cost is unknown.
Never add the full reservation total to reported charges. Settlement errors
can leave the authoritative ledger above the reported sum. Local traces are
diagnostic aids, with no tamper-proof audit or remote monitoring guarantee.

### Index maintenance

The default SQLite database and its WAL and shared-memory files live outside
`data/private/knowledge_index/`. Week 2 refresh and rebuild retire obsolete
Chroma IDs in the knowledge collection. They have no Week 3 deletion path.
[Temporary tests](../../tests/test_investigation_trace.py) cover deletion,
rebuild, moving the index tree away, reading a committed ticket and deciding
a pending proposal. Preserve the shared `knowledge_index/spend.json` ledger
during manual maintenance. Never clear all of `data/private/` to reset an index.

Custom storage directories are host-owned and retain their explicit path.
Keep them out of disposable trees. There is no automatic migration of a
pre-Step 8 database under the old default index directory. Preserve any such
database and sidecars before maintenance. Pre-trace checkpoints lack earlier
event telemetry.


## Step 9 host session

Keep the demo on loopback for one trusted operator. The UI reads no dashboard
or upload state. Only an explicit submission with its own consent can start
paid work. The permission covers one bounded segment, including permitted
retries. Continuations use a new unchecked control. Approval and rejection
are separate local buttons with no default choice.

The single-use secret stays in a non-widget server-side session entry.
The host removes it before dispatch and never includes it in widget keys,
browser output, callback arguments, URLs or the activity trace. Review
displays the investigation reference inside the exact proposal. It cannot
authorise a decision by itself. The interface renders untrusted fields as
plain text and uses fixed failure messages. Session reset abandons any
unsubmitted proposal or clarification without changing durable records.

SQLite persists beyond the browser session. There is no UI recovery of lost
capabilities, user authentication or automatic cleanup. If a host call fails
after a possible transaction, inspect local records before starting over.
Single-use claims protect the same proposal. A fresh investigation can
produce a separate proposal for the same incident.

## Final review scope

The final offline review checked tracked files, non-ignored additions, reachable
Git history and runtime exclusions. Credential-like strings and example email
addresses in negative tests are synthetic. The template leaves credentials
empty. The scan found no confirmed leaked credentials or personal records.
Git authorship metadata remains visible to repository readers. Automated
patterns and contextual review cannot certify that all content is safe.

The [Week 2 dependency assessment](../week2_security.md) recorded eight
advisories across ChromaDB 1.5.9 and orjson 3.13.0. Both versions remain
installed. Offline compatibility checks do not reassess vulnerabilities.
No online advisory refresh was performed. Keep this local, synthetic-only
demo on loopback and reassess dependencies before expanding deployment.
