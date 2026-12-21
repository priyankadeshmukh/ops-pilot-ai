---
document_id: TG-LG
title: "Login redirects and slow session renewals"
source_system: ServiceNow
service: Lumen Gate
owner: Access Operations
version: "2.4"
status: Published
created: "2026-09-21"
last_updated: "2026-12-13"
related_incidents: [INC-2026-0007, INC-2026-0011, INC-2026-0183, INC-2026-0197]
---

# Login redirects and slow session renewals

## B1 | Ask for the last successful action

“I sign in and land back on the login page.” This report has two common explanations. A gateway can reject a valid callback when its key cache is behind. A browser can also discard a perfectly valid session cookie when a portal alias falls outside the cookie scope. Both paths return the same screen. Ask for the hostname label, whether the directory challenge succeeded and whether a clean profile reproduces it.

## B2 | Clean-profile comparison

Use a test account on the approved portal address and on the reported alias. Preserve the original profile for comparison. Check the order of challenge accepted, callback accepted and session present on the next request.

| Trace | Meaning | Next step |
| --- | --- | --- |
| LG-SIG-041 before session issuance | Signature rejection | Compare pool and issuer revisions under RB-LG A2 |
| LG-CK-041 after callback acceptance | Cookie absent on the next request | Compare alias and cookie scope |
| LG-DIR-408 during renewal | Directory wait expired | Follow B3 |

If only the alias fails and the gateway issued a session, reproduce once on the canonical address. A successful control supports a scope mismatch. Give the alias pair to the portal owner for a route correction. Avoid widening the cookie scope. A blank trace warrants a name-resolution check rather than a cache refresh.

## B3 | Directory queue

For a timeout on an existing session, compare active leases, idle leases and waiting renewals in the directory pool. A saturated pool with old idle leases and a rising wait count supports exhaustion. INC-2026-0011 was resolved by recycling idle connections and confirming normal renewal latency. Ask Access Operations to isolate expired idle leases before considering the same action. Never recycle active binds.

Measure three renewal probes against the pre-incident baseline. If waits persist with available leases, escalate the directory response trace. INC-2026-0183 remains In Progress in North. A slow refresh alone cannot confirm exhaustion, just as the P1 loop in INC-2026-0197 cannot be closed on the history of INC-2026-0007.
