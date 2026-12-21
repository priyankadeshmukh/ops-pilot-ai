---
document_id: PM-EV
title: "East vault snapshot blocked by an orphaned lease"
source_system: ServiceNow
service: Ember Vault
owner: Storage Operations
version: "1.0"
status: Final
created: "2026-09-26"
last_updated: "2026-09-28"
related_incidents: [INC-2026-0024]
---

# East vault snapshot blocked by an orphaned lease

## E1 | Customer impact

INC-2026-0024 · P3 · Resolved · East

The scheduled backup stopped reporting progress on 23 September 2026. One team could continue using its previous restore point while Storage Operations checked whether a new backup was still writing. An older restore point did not cover edits made since that backup. The case opened at 18:32:29 UTC and closed on 26 September at 00:23:29 UTC.

## E2 | Evidence chain

The scheduler displayed a pending replacement and an interrupted predecessor, EV-RUN-72. The catalog still named EV-RUN-72 against lease EV-LS-803. Two observations showed the same owner and no writer heartbeat. The later observation was beyond the recorded expiry. A read against the live vault succeeded and a staging control could allocate space.

The first hypothesis was a stalled copy stream. That would normally leave an active writer and a lease renewal even when copied bytes plateau. Neither was present. The replacement had never entered the copying phase. Its failure code was EV-LOCK-507, which accounts for the misleading zero-byte counter.

## E3 | Restoration and verification

An interrupted run left a stale snapshot lock. Storage Operations cleared the orphaned lock and verified the replacement snapshot. The replacement acquired a different lease, copied objects and sealed its manifest. A sample restore matched the stored digest. The previous verified snapshot stayed available throughout recovery.

The team recorded the replacement manifest before closing the case. A job changing from pending to running would have been inadequate evidence. The review found no reason to delete staged parts or change object retention.

## E4 | Action register

Backup engineering should show the scheduler state and catalog owner together in the operator view. Storage Operations should retain paired observations in incident updates. The run and lease references above identify one historical event only. Use RB-EV E3 for the approval and recovery sequence.
