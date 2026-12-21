---
document_id: TG-EV
title: "Vault triage worksheet for error 507"
source_system: Confluence
service: EmberVault
owner: Storage Operations
version: "2.0"
status: Published
created: "2026-10-01"
last_updated: "2026-12-11"
related_incidents: [INC-2026-0021, INC-2026-0024, INC-2026-0161, INC-2026-0173]
---

# Vault triage worksheet for error 507

EMBER VAULT   /   STORAGE DESK     |     Shift reference

## E1 | Read the prefix

A report of “507” is incomplete. Ask whether the failed action was a new file upload or acquisition of a backup lease. Record the region and operation reference. The storage console shortens both error strings in its compact view. Expand the event before selecting a procedure.


## E2 | Staging worksheet

EV-PART-507      /     allocation denied
- Collect the staging shard and upload reference.
- Check bytes reserved by active sessions separately from abandoned parts.
- Compare a small object with a multipart transfer. If the session disappears before allocation and the remote connection drops, ask Network Operations to check DR-PATH-413 first.

In INC-2026-0021 abandoned parts consumed staging space. An allocation denial on a healthy transport is the useful clue. INC-2026-0161 is still In Progress. Its title alone cannot distinguish the two paths.

Internal training copy    •    Storage desk    •    Printed copies expire at shift end



EMBER VAULT   /   STORAGE DESK     |     Shift reference

##E3 | Backup worksheet

EV-LOCK-507     /    catalog lease denied

Signal | First reading | Second reading
--- | --- | ---
Scheduler | run ID and terminal state | same run still terminal
Catalog | owner and expiry UTC | same owner, expiry passed
Writer | last heartbeat | no new heartbeat | check both nodes

Take the readings five minutes apart. Compare the scheduler run ID with the catalog owner on each pass. Confirm the writer view on both nodes. Record a missing reading as unknown. Halt if either node is unreachable or ownership changes. The worksheet collects evidence only. RB-EV E3 governs release.

## E4 | Handoff

INC-2026-0024 is the closed East example. For INC-2026-0173, West, In Progress, request the two readings before proposing a cause. Attach the scheduler and lease references, never the object list. Route unknown ownership to Storage Operations.

Internal training copy    •    Storage desk    •    Printed copies expire at shift end
