---
document_id: RB-DR
title: "Drift Relay portal lookup and transfer recovery"
source_system: Confluence
service: Drift Relay
owner: Network Operations
version: "3.5"
status: Approved
created: "2026-07-20"
last_updated: "2026-12-13"
updated_time_utc: "19:30:00"
related_incidents: [INC-2026-0022, INC-2026-0029, INC-2026-0175, INC-2026-0188, INC-2026-0196]
---

# Drift Relay portal lookup and transfer recovery

## D1 | Locate the last good boundary

Ask whether the session failed to start, failed at authentication or dropped after bytes began to move. An internal name must resolve before the gateway can receive a fresh callback. An existing session can keep a cached address even while new lookups fail. Compare a new portal request with a sustained synthetic transfer on the affected route.

INC-2026-0175 is Open for North lookups. INC-2026-0188 is In Progress for East disconnects. INC-2026-0196 is Open for South disconnects. These reports describe impact. Keep separate traces until the evidence links them.

## D2 | Resolver drift

For DR-DNS-502 compare the approved forwarding revision for the portal zone with the revision loaded by each regional resolver. Use an uncached test label and capture the response from a healthy region as a control. If all resolvers have the approved revision but the target is unavailable, escalate to the zone owner. Reloading a correct rule will not restore its upstream.

When a stale revision is confirmed, have Network Operations drain one resolver and reload its approved forwarding rules. Verify an uncached lookup and a portal request through that resolver. Restore it to service before moving to the next node. On regression keep it isolated and return lookups to the last verified resolver. INC-2026-0022 records this failure class.

## D3 | Sustained transfer loss

For DR-PATH-413 obtain the paired measurements in TG-DR D2. Confirm that the negotiated tunnel sizes disagree and that loss follows the larger payload. Obtain the approved route profile from the transport owner. Align both ends during an authorized change window. Never copy a profile from another region.

Repeat the same transfer for fifteen minutes. Require matching end-to-end digests, no reconnects and no rise in oversize drops. If any check fails, restore the saved profile pair and route the evidence to Network Operations. INC-2026-0029 is the resolved South example.

## D4 | Escalation

Page the network incident lead immediately for all-region loss without a workaround. For a regional issue include route label, affected operation, UTC interval and the control outcome. A callback rejection after a successful lookup belongs with Access Operations. A staging denial after a clean transfer belongs with Storage Operations.
