---
document_id: RB-EV
title: "Ember Vault staging and snapshot recovery"
source_system: Confluence
service: Ember Vault
owner: Storage Operations
version: "5.0"
status: Approved
created: "2026-07-07"
last_updated: "2026-12-11"
related_incidents: [INC-2026-0021, INC-2026-0024, INC-2026-0161, INC-2026-0173]
---

# Ember Vault staging and snapshot recovery

## E1 | Select the affected path

File uploads fail while existing files remain readable. Compare a small new upload with a read of a known object in the same region. The write path allocates staging parts before publishing an object. Snapshot jobs first acquire a lease in the backup catalog. A green read probe does not exercise either dependency.

INC-2026-0161 is In Progress for North uploads. INC-2026-0173 is In Progress for a West backup. Maintain separate timelines. No cause has been verified for either case.

## E2 | Reclaim expired parts

EV-PART-507 refers to allocation in staging. Compare reserved bytes with bytes attributed to live upload sessions. Take two inventory snapshots five minutes apart. Match candidate parts to session IDs. Exclude sessions with a live writer, an unexpired reservation or a retention hold. If ownership cannot be determined, stop and request a Storage Operations review.

Use the approved expired-parts cleanup in preview mode. The storage lead compares the candidate list with both inventories before authorizing a single shard. Save the manifest. Stop further shards on any ownership change. Recheck capacity and complete a new multipart upload, then read it back and compare its digest. This was the recovery class for INC-2026-0021.

## E3 | Release a snapshot lease

INC-2026-0024 is the resolved East example. EV-LOCK-507 means the backup catalog denied a snapshot lease. First obtain the paired scheduler and catalog readings described in TG-EV E3. A stale progress graph alone is insufficient. Require a terminal prior run, an expired lease and no active writer on both readings. If the lease owner changes, abort the release.

With backup lead approval, release only that orphaned lease through the catalog and submit one replacement job. Preserve the last verified restore point. Watch for a new lease ID, increasing copied bytes and a completed manifest. Compare its object count with the source inventory and perform a sample restore into the isolated verification area.

## E4 | When to stop

Escalate immediately if an active writer and an expired lease coexist or if a restore check fails. Suspend further replacement jobs and attach the lease history to the backup case. Never infer that a staging cleanup will release a snapshot lease.
