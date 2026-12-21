---
document_id: RB-LG
title: "Recover a Lumen Gate sign-in loop"
source_system: Confluence
service: Lumen Gate
owner: Access Operations
version: "3.2"
status: Approved
created: "2026-08-05"
last_updated: "2026-12-13"
related_incidents: [INC-2026-0007, INC-2026-0197, INC-2026-0199]
---

# Recover a Lumen Gate sign-in loop

## A1 | Intake and scope

A user completes authentication and immediately sees the login page again. Ask whether the loop begins before the directory challenge, on return to the portal, or only when an existing session renews. Record the region, UTC minute and synthetic trace reference. Never paste cookies or signing material into the case.

INC-2026-0197 is P1 In Progress across all regions. Page Access Operations and the incident commander immediately. INC-2026-0199 is P2 Open in West. Keep the two case records separate until traces establish a common failure. Neither has a confirmed diagnosis at this cutoff.

## A2 | Follow the callback

1. Run the clean-browser check in TG-LG B2. If the callback host fails to resolve, hand the lookup trace to Network Operations before touching the gateway.
2. In the Access console, compare the public revision advertised by the issuer with the revision loaded by each gateway pool. Use the same issuer and a fresh trace for both readings. Scheduled overlap between valid revisions is normal.
3. Require both a rejected callback marked LG-SIG-041 and a missing active revision in the failing pool. A stale gauge alone can lag a deployment. If the issuer itself disagrees across regions, freeze local changes and page the issuer owner.

## A3 | Change one pool

With incident lead approval, drain one affected worker from new traffic. Use Refresh signing metadata for that worker only. Compare the loaded revision with the active issuer revision and complete two new synthetic sign-ins through the isolated worker. Restore traffic gradually, repeating the check before advancing to another pool.

If either sign-in fails, keep the worker drained, preserve the revision readings and return traffic to the last verified pool. Stop if a healthy pool loses capacity. Do not bypass signature checks or rotate the issuer key as a troubleshooting shortcut.

## A4 | Acceptance

Check one fresh callback and one existing-session renewal per affected region. Watch callback rejection counts for ten minutes after the last pool returns. Record the window and any residual directory timeouts separately. INC-2026-0007 is a precedent for refreshing stale metadata, not evidence that today's reports have the same cause.
