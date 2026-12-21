---
document_id: PM-LG
title: "East callback loop after issuer rollover"
source_system: ServiceNow
service: Lumen Gate
owner: Access Operations
version: "1.0"
status: Final
created: "2026-09-17"
last_updated: "2026-09-19"
related_incidents: [INC-2026-0007]
---

# East callback loop after issuer rollover

## A1 | Impact and timeline

INC-2026-0007 · P2 · Resolved · East · Access Operations

On 16 September 2026 at 04:22:40 UTC multiple teams reported that a successful authentication returned them to the sign-in page. Existing sessions continued to display cached pages, which initially made the failure appear intermittent. The incident record closed at 20:08:40 UTC on the same day.

## A2 | What separated the hypotheses

The initial report read “I sign in and land back on the login page.” A second browser on a different workstation reproduced the loop. The directory accepted the challenge, the callback arrived at the gateway and the gateway emitted LG-SIG-041. The final redirect happened before a portal session was established.

The issuer showed revision LUM-R18. The East worker still reported LUM-R17 and lacked the active revision. A control worker with R18 accepted the same type of synthetic callback. Directory wait time stayed near its normal range. Clearing a browser profile would have made the comparison harder without changing the worker state.

## A3 | Cause and restoration

A stale signing key remained in the gateway cache after rollover. Access Operations refreshed the key cache and verified new sessions. A fresh browser completed the challenge and reached the portal without a second redirect. Existing-session renewal also succeeded. The team recorded the control comparison before closing the incident.

The important distinction was where the transaction stopped. A successful directory challenge established that the user got through one dependency. It did not establish that the gateway could validate the returned signature.

## A4 | Follow-up decisions

The rollover checklist should compare the active issuer revision with every serving pool, including low-traffic workers. Add a post-change check that follows redirects through to the final session. Keep revision identifiers in the change log and exclude the key contents. R17 and R18 describe this event only. Consult RB-LG for the current procedure.
