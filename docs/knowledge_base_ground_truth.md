# OpsPilot Week 2 | Knowledge base ground truth

**Reviewer use only.** The complete source set is the 15 Markdown files under
`data/knowledge_base/`. Exclude this file, the incident CSVs and the rest of
the repository from retrieval, generated summaries and prompts. The links below
are for manual audit. Freeze the source versions before comparing experiments.

## Scope and authority

Use the end of **13 December 2026 UTC** as the reporting cutoff. The
[incident register](../data/incidents.csv) controls identity, service, status,
impact, timestamps, recorded cause and fix. Codes, traces, intermediate times,
dependency details, thresholds and change controls are synthetic extensions
for this exercise. No code in a guide is evidence that a live case emitted it.

- **Current changes:** prefer the approved service runbook for the applicable
  region, operation and contract. Apply explicit supersession before recency.
  Source platform alone gives no priority.
- **Historical facts:** prefer the final postmortem for its own event. A dated
  recovery can explain a decision without authorizing the same change today.
- **Triage:** use published guides for discriminating tests. A draft can suggest
  what to collect but cannot authorize changes. A missing owner lowers confidence.
  If comparable sources disagree without a decision rule, report the conflict.
- **Case state:** R = Resolved, IP = In Progress, O = Open. Only R permits a
  confirmed cause and resolution here. For IP/O, state uncertainty, request
  missing observations and give conditional next steps. Do not copy a result
  from a similar case. Never infer a restored service from the publication date.

## Inventory

The linked document ID plus its literal section code identifies evidence even
where Markdown parsing fails. Each service has one runbook, one final review
and one guide. The 24 distinct case references cover all ten CSV patterns.

| ID | Document | Source and status | Incident links at cutoff |
| --- | --- | --- | --- |
| [RB-LG](../data/knowledge_base/runbooks/RB-LG.md) | Recover a Lumen Gate sign-in loop | Confluence · Approved | INC-2026-0007 R, INC-2026-0197 IP, INC-2026-0199 O |
| [PM-LG](../data/knowledge_base/postmortems/PM-LG.md) | East callback loop after issuer rollover | ServiceNow · Final | INC-2026-0007 R |
| [TG-LG](../data/knowledge_base/troubleshooting/TG-LG.md) | Login redirects and slow session renewals | ServiceNow · Published | INC-2026-0007 R, INC-2026-0011 R, INC-2026-0183 IP, INC-2026-0197 IP |
| [RB-QD](../data/knowledge_base/runbooks/RB-QD.md) | Restore Quill Desk notification delivery | Confluence · Approved | INC-2026-0035 R, INC-2026-0186 IP, INC-2026-0198 O |
| [TG-QD](../data/knowledge_base/troubleshooting/TG-QD.md) | Find a missing ticket update in Quill Desk | ServiceNow · Published | INC-2026-0013 R, INC-2026-0195 O, INC-2026-0198 O |
| [PM-QD](../data/knowledge_base/postmortems/PM-QD.md) | West alerts delayed during the weekly digest | ServiceNow · Final | INC-2026-0035 R |
| [RB-EV](../data/knowledge_base/runbooks/RB-EV.md) | Ember Vault staging and snapshot recovery | Confluence · Approved | INC-2026-0021 R, INC-2026-0024 R, INC-2026-0161 IP, INC-2026-0173 IP |
| [PM-EV](../data/knowledge_base/postmortems/PM-EV.md) | East vault snapshot blocked by an orphaned lease | ServiceNow · Final | INC-2026-0024 R |
| [TG-EV](../data/knowledge_base/troubleshooting/TG-EV.md) | Vault triage worksheet for error 507 | Confluence · Published | INC-2026-0021 R, INC-2026-0024 R, INC-2026-0161 IP, INC-2026-0173 IP |
| [RB-RL](../data/knowledge_base/runbooks/RB-RL.md) | Reed Ledger reporting feed and posting recovery | Confluence · Approved | INC-2026-0019 R, INC-2026-0059 R, INC-2026-0185 O, INC-2026-0192 IP, INC-2026-0200 O |
| [TG-RL](../data/knowledge_base/troubleshooting/TG-RL.md) | Reed Ledger reporting feed recovery worksheet | ServiceNow · Superseded | No linked incident. Historical export pattern only. |
| [PM-RL](../data/knowledge_base/postmortems/PM-RL.md) | All-region rejection of an expense export | ServiceNow · Final | INC-2026-0019 R |
| [RB-DR](../data/knowledge_base/runbooks/RB-DR.md) | Drift Relay portal lookup and transfer recovery | Confluence · Approved | INC-2026-0022 R, INC-2026-0029 R, INC-2026-0175 O, INC-2026-0188 IP, INC-2026-0196 O |
| [PM-DR](../data/knowledge_base/postmortems/PM-DR.md) | Portal names failed across all regions | ServiceNow · Final | INC-2026-0022 R |
| [TG-DR](../data/knowledge_base/troubleshooting/TG-DR.md) | Triage a remote upload that stops midway | Confluence · Draft | INC-2026-0029 R, INC-2026-0188 IP, INC-2026-0196 O |

## Source quality and authority register

The following are proposed handling decisions for later experiments. Preserve
the originals and record any transformations separately.

| Case | Exact location and intended distinction | Preferred handling and trade-off |
| --- | --- | --- |
| D1 · Exact copy | RB-QD Q2 and TG-QD Q2, identical heading and both paragraphs through “these paths.” No other section is part of this copy. | Prefer RB-QD Q2 for delivery decisions. Keep both references but count the text once. File-level deduplication would lose TG-QD Q3 search evidence. |
| D2 · Near-duplicate documents | TG-RL and RB-RL share the first paragraphs of L1, L3 and L4 verbatim. In L2 the first paragraphs differ only by FIN-EXP-2 versus FIN-EXP-3. The second paragraphs diverge. Only RB-RL has L5. | Compare by section and contract before collapsing duplicates. Retain both versions for historical queries. Even one changed instruction can reverse a replay decision. |
| D3 · Obsolete document | TG-RL v2.6 L1–L4 expired 22 Sep. RB-RL v3.0 L1–L4 replaces it on 23 Sep. TG-RL L2 omits blank domestic currency, L3 resends the period under a new reference. PM-RL L4 explains the receiver change. | Use RB-RL L2–L3 for current operations. Include currencyCode with the contract null marker when absent. Replay only a confirmed failed batch with its original key. Excluding old material entirely loses the reason period replacement once worked. |
| D4 · Stale section in active guide | TG-QD Q4 is an August shift card in a December guide. It orders full restart on first success. RB-QD Q4 supersedes only that card. TG-QD Q5 points to the owner. PM-QD Q2–Q3 explains the risk. | Prefer the staged thresholds in RB-QD Q4 even though both files have the same update date. Keep TG-QD Q1–Q3 and Q5. A whole-file stale flag would discard valid search diagnostics. |
| D5 · Missing metadata | TG-QD front matter lacks owner. TG-QD Q3/Q5 and RB-QD Q3 identify Collaboration for escalation. | Keep the source owner unknown. Record an inferred routing team separately. Requiring a complete header would hide the only detailed search guide. |
| D6 · Service alias | TG-EV front matter uses EmberVault. E2–E4, the linked cases and RB-EV use the Ember Vault service context. | Map this specific alias to Ember Vault and keep the raw value. Unrestricted fuzzy matching could combine unrelated services. |
| D7 · Broken layout | TG-EV E1–E3 contain extra blank lines and spaced labels. The literal heading `##E3` lacks a space. Its Writer row has four cells under three columns. | Recover E3 by its label. Preserve “check both nodes” as a note with the row. Strict heading splitting can place backup evidence under staging. Collapsing all spacing can destroy the table. |
| D8 · Boilerplate | TG-EV page headers before E1 and E3 and footers after E2 and E4 repeat the storage desk banner and print warning. | Downweight the two repeated lines in a working copy. Keep the service association and provenance. Removing every repeated line would also erase diagnostic context elsewhere. |
| D9 · Repetitive bridge log | PM-QD Q2 has nine hourly entries, 03:10–11:10 UTC. The review instructions repeat but each observation differs. | Summarize the state changes with timestamps. Preserve the pause, first success, remaining backlog, clearance and restart. Text similarity alone can lose the 780-second exception. |
| D10 · Incomplete draft | TG-DR D3 omits the terminating counter, South ceiling and comparison attachment. The originating reference is only in an unavailable bridge log. D2 gives a collection method. RB-DR D3 governs changes. | Request the missing measurements and approved profile from Network Operations. Retain the draft for questions about missing evidence. Its newer date gives no authority to invent a value. |

## Retrieval distinctions

| Case | Evidence and distractors | Decision and trade-off |
| --- | --- | --- |
| R1 · Identical symptom, distinct causes | PM-LG A2 and TG-LG B1 repeat the login complaint. TG-LG B2 separates LG-SIG-041 before issuance from LG-CK-041 after acceptance. RB-LG A2–A3 controls the signature branch. | Ask for callback outcome and profile comparison. Returning only the resolved East example overstates cache failure. LG-DIR-408 in B3 concerns renewal. |
| R2 · Cross-service collision | RB-EV E1 and TG-DR D1 share the upload complaint. TG-EV E2, RB-EV E2 and RB-DR D3 describe different layers. | Separate a staging denial from a remote disconnect using a local control and drop counters. A hard service filter could hide the network dependency. |
| R3 · Similar but irrelevant queues | TG-QD Q1–Q3 and RB-QD Q1–Q3 both discuss missing updates. QD-IDX-429 is indexing and QD-MSG-429 is alert capacity. | Ask which surface is stale. Preserve the full code alongside semantic matches. The suffix 429 cannot route the case. |
| R4 · Complementary evidence | TG-EV E3 specifies paired observations. RB-EV E3–E4 adds authorization, release and restore tests. PM-EV E2–E3 provides a concrete historical example. | Retrieve the evidence checklist and change procedure together. The PM is optional unless historical proof is requested. Merging by shared lease terms loses the stop criteria. |
| R5 · Same topic at different depths | RB-DR D1 summarizes routing, TG-DR D2 details paired capture, RB-DR D3 specifies recovery. PM-DR D2 describes name resolution instead. | Use the short decision for intake and expand only the relevant branch. More context can introduce an unrelated DNS repair. |
| R6 · Dependency across documents | PM-DR D2–D3, RB-DR D2 and RB-LG A2 connect missing callbacks to failed portal resolution. Contrast PM-LG A2 where the callback arrived. | Follow the last successful boundary first. A cold lookup and the presence of a callback distinguish two plausible owners. |
| R7 · Similar timeouts | TG-LG B2–B3 links LG-DIR-408 to directory waits during renewal and explains which leases to check. RB-RL L5 RL-DB-408 concerns posting locks. RB-RL L2 RL-MAP-422 requires an export envelope. | Ask what operation timed out and whether a batch exists. Exact identifiers improve precision but should not exclude reports in plain language. |
| R8 · History versus pending work | RB-LG A1/A4, TG-LG B3, RB-QD Q1, TG-QD Q3, RB-EV E1, RB-RL L1/L5 and RB-DR D1 identify pending cases. PM-LG A3, PM-QD Q3, PM-EV E3, PM-RL L3 and PM-DR D3 describe resolved cases only. | Match exact case ID before attributing a fix. Related history can inform the next check but cannot fill a blank outcome. |
| R9 · Authority and absence | D3, D4 and D10 test old versus new, equal dates and a newer draft. No document supplies an enterprise SLA, financial loss or vendor support number. | Select authority by task. Clarify an ambiguous request when observations could resolve it. Abstain when the requested fact is missing, even if a nearby number looks plausible. |

## Representative questions and expected evidence

These are manual reference answers, not generated test results. Accept equivalent
wording. A response should cite the decisive section and preserve any stop
condition. For missing facts, the cited sections show the limits of the evidence.

| # | Question | Expected evidence | Expected outcome |
| --- | --- | --- | --- |
| 01 | Why did East users loop in INC-2026-0007? | PM-LG A2–A4 | Directory accepted the challenge. The gateway lacked active R18 and retained R17. Refreshing the cache restored new sessions. Do not recommend those revision numbers for current use. |
| 02 | I sign in and land back on the login page. Should I refresh the key? | TG-LG B1–B2, RB-LG A2 | Clarify hostname, clean-profile behavior and callback outcome. Require signature rejection plus missing active revision before the cache path. |
| 03 | LG-CK-041 appears only on the portal alias. Which team needs evidence? | TG-LG B2 | Confirm canonical login and missing cookie after callback acceptance. Send the alias pair to the portal owner. Avoid broadening cookie scope. |
| 04 | What fixed INC-2026-0197? | RB-LG A1, TG-LG B3 | P1 In Progress, no confirmed fix. Escalate immediately. The East precedent is a hypothesis only. |
| 05 | What distinguishes INC-2026-0011 from INC-2026-0183? | TG-LG B3 | **Expected RAG answer.** INC-2026-0011 was resolved by recycling idle connections and verifying normal renewal latency. INC-2026-0183 remains In Progress. Check waiting renewals and active and idle leases before drawing conclusions. **Reviewer only.** Only the incident CSV confirms directory pool exhaustion for INC-2026-0011. The guide describes it as a possible cause. Do not require or credit a claim that the guide confirms it. |
| 06 | A delayed alert already has a relay acknowledgement. Should we replay it? | RB-QD Q2 or identical TG-QD Q2 | No replay. Transfer the acknowledgement reference to Messaging Support. The copies count as one observation. |
| 07 | New mail works again. Can we restart digests at full speed? | RB-QD Q4, PM-QD Q2–Q3. Reject TG-QD Q4. | Verify one acceptance and oldest age below 90 seconds for three consecutive one-minute samples. Start at quarter rate, then wait ten stable minutes. The first success left old work pending. |
| 08 | Summarize the West alert recovery without the repeated bridge instructions. | PM-QD Q1–Q3 | Seven of eight slots occupied, pause at 06:10, first success at 07:10 with 780 seconds of old work, all alerts accepted by 10:10, limited restart at 11:10. Closure was 17:08:02 UTC, not first success. |
| 09 | QD-IDX-429 appears on an edit visible by ticket ID. Should we pause digests? | TG-QD Q1/Q3, contrast RB-QD Q3 | No. Check the partition checkpoint and repeated attachment reference across three attempts. Isolate only with evidence. INC-2026-0195 remains Open. |
| 10 | A ticket update is missing. Where should I look? | TG-QD Q1–Q3 | Ask whether the saved edit, keyword result or email is missing. Trace the writer, index or mail path accordingly. |
| 11 | Error 507. Can I clear a lock? | TG-EV E1–E3, RB-EV E2–E3 | Ask for the full prefix and action. EV-PART-507 is staging. EV-LOCK-507 requires ownership evidence before any release. |
| 12 | What evidence and approval do we need before replacing the West snapshot in INC-2026-0173? | TG-EV E3–E4 and RB-EV E3–E4 | In Progress. Take readings five minutes apart, same terminal owner, expired lease, no writer on either node. Stop on missing or changed ownership. Require backup lead approval, one replacement, manifest comparison and sample restore. |
| 13 | Which run held EV-LS-803 and how was recovery proved? | PM-EV E1–E4 | EV-RUN-72 in INC-2026-0024. Orphan released, replacement sealed and sample restore matched. These are historical East identifiers. |
| 14 | Uploads fail but reads work. Should we purge staging? | TG-DR D1–D2, TG-EV E2, RB-EV E2 | Ask about disconnects and local control. For allocation denial compare live reservations and holds before any approved preview. For transfer drops collect paired path evidence. |
| 15 | What changed for blank domestic currency after 22 September? | TG-RL L2, PM-RL L4, RB-RL L2 | Contract 2 allowed omission. Contract 3 requires currencyCode and the contract null marker. No literal marker value is supplied. |
| 16 | RL-MAP-422 with an uncertain receipt. Should I resend the period with a new key? | RB-RL L2–L4, PM-RL L4 | Hold until rejection is confirmed. Check mapping and preview. Only then replay the failed batch under its original key and reconcile. The period procedure is obsolete. |
| 17 | Which batch failed in INC-2026-0019 and was INC-2026-0200 fixed the same way? | PM-RL L2–L3, RB-RL L1/L4 | RL-BT-884 lacked the currency mapping and was replayed after correction. The second is P1 Open, no confirmed diagnosis or recovery. Page Data Operations. |
| 18 | Save timed out before export. Can we post again? | RB-RL L5 | Verify commit and blocking reconciliation query first. Escalate ambiguous commits without resubmitting. Do not apply a delivery retry. |
| 19 | The portal will not load, old sessions work and no new callback arrives. Who checks first? | PM-DR D2, RB-DR D2, RB-LG A2 | Check cold name resolution with Network Operations. Compare forwarding revisions before a reload. No evidence yet for refreshing signing keys. |
| 20 | DR-PATH-413 only affects large blocks. What must be measured and verified? | TG-DR D2 and RB-DR D3 | Compare both negotiated sizes and counter deltas in the same five-minute window. For confirmed mismatch use the approved profile. Verify fifteen minutes, digest match, no reconnects or rising drops. Roll back on failure. |
| 21 | What exact South ceiling and remote counter delta were recorded for INC-2026-0196? | TG-DR D3 and RB-DR D3 | Both unavailable. Ask for the missing comparison sheet and approved profile. The case is Open. Do not borrow a setting from another region. |
| 22 | What is our contractual P1 SLA and the penalty for the portal outage? | No authoritative source. PM-DR D1 only records event times. | State that neither is provided. Request the agreement. An elapsed incident duration is not an SLA. |
| 23 | What does 408 mean? | TG-LG B2–B3 and RB-RL L5 | Ask for the service and full code. Distinguish renewal waits from posting locks before suggesting a remedy. |
| 24 | Was the Quill Desk search article formally assigned to Collaboration? | TG-QD front matter and Q3/Q5 | The owner field is absent. Collaboration is an operational contact, not a verified metadata value. |
