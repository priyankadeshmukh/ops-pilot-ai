---
document_id: RB-QD
title: "Restore Quill Desk notification delivery"
source_system: Confluence
service: Quill Desk
owner: Collaboration
version: "4.1"
status: Approved
created: "2026-08-11"
last_updated: "2026-12-13"
related_incidents: [INC-2026-0035, INC-2026-0186, INC-2026-0198]
supersedes: [TG-QD#Q4]
---

# Restore Quill Desk notification delivery

## Q1 | Dispatch

Ticket history advances but email arrives late. The write service commits to the portal first. A separate publisher hands an event to the shared alert and digest workers. The mail relay is the final boundary owned by another team. Search consumes a different stream.

INC-2026-0186 is In Progress in West and INC-2026-0198 is Open in North. Start a trace in each region. Do not assume a single queue just because both reports mention notification delay.

## Q2 | Prove the delivery gap

Choose one synthetic ticket update with a visible portal commit. Record its event reference and UTC commit time. In Delivery Monitor, follow that reference from queue admission through worker pickup to mail relay acceptance. Compare the age of the oldest alert with the age of the oldest digest. A digest waiting behind alerts is a different condition from alerts waiting behind a digest.

If the relay already acknowledged the alert, keep the acknowledgement reference and transfer the case to Messaging Support. Never replay an acknowledged event. If the portal has no committed update, return to the ticket writer. Queue depth alone cannot distinguish these paths.

## Q3 | Protect alert capacity

QD-MSG-429 means the alert lane has exhausted its reserved slots. Check the digest share and the oldest alert age twice, two minutes apart. If digests occupy more than half the workers and alert age rises across both samples, ask the Collaboration duty lead to pause new digest admissions in the affected region. Let accepted jobs finish. Keep the alert publisher enabled.

If alert age continues to rise for five minutes after the pause, restore the prior admission setting and page the worker owner. Include the sample times, lane weights and last relay acknowledgement. Do not purge queued work. With no active digest, take the publisher trace to Collaboration instead.

## Q4 | Resume in stages

Send a test update and verify exactly one relay acceptance for its event. Require oldest alert age below 90 seconds for three consecutive one-minute samples before enabling digests at quarter rate. Return to the previous rate after ten stable minutes. Pause the ramp if alerts queue again.

Record the oldest remaining alert and any missing event references in the handoff. PM-QD documents INC-2026-0035 and explains why the first successful delivery alone is a poor recovery signal.
