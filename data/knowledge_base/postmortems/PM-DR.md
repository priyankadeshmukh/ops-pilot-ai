---
document_id: PM-DR
title: "Portal names failed across all regions"
source_system: ServiceNow
service: Drift Relay
owner: Network Operations
version: "1.0"
status: Final
created: "2026-09-24"
last_updated: "2026-09-25"
related_incidents: [INC-2026-0022]
---

# Portal names failed across all regions

## D1 | Incident window

INC-2026-0022 · P1 · Resolved · 23 September 2026

The first report at 15:33:58 UTC described a portal that would not open. Internal portal names failed across all regions with no usable workaround. The case closed at 19:25:58 UTC. Network Operations owned the incident. Access Operations helped locate the point at which fresh sign-ins stopped.

## D2 | Why the portal looked unhealthy

Some existing sessions still displayed a page. Fresh requests produced no corresponding callback at Lumen Gate. A test session using an address cached before the incident reached the portal, while a clean client could not resolve the name. The apparent difference between signed-in and signed-out users initially resembled an identity failure.

The resolver trace returned DR-DNS-502. The active forwarding set still selected the retired portal destination. The approved revision on the distribution service was newer than the loaded revision. The test against the approved destination succeeded. The service behind the portal was reachable when the name resolved.

## D3 | Restoration

A resolver retained obsolete forwarding rules. Network Operations reloaded the forwarding rules and checked portal lookups. The operations bridge verified the uncached name first, then followed a new request to the sign-in page in each affected region. The post-change check deliberately avoided relying on a previously cached success.

The team saw new callbacks arrive again. No signing key refresh was required. The final verification included a previously failing client and a control client that had been healthy before the change.

## D4 | Prevention

Monitor the difference between published and loaded revisions. Pair a cold name lookup with the existing portal availability probe. Cache hits alone can keep a health display green after a target retires. Retain the probe sequence for review so a future operator can distinguish a name lookup failure from an application redirect.
