---
document_id: TG-QD
title: "Find a missing ticket update in Quill Desk"
source_system: ServiceNow
service: Quill Desk
version: "2.7"
status: Published
created: "2026-09-25"
last_updated: "2026-12-13"
related_incidents: [INC-2026-0013, INC-2026-0195, INC-2026-0198]
---

# Find a missing ticket update in Quill Desk

## Q1 | Is the update missing from search or mail?

Open the ticket by reference. Ask for the timestamp of the latest saved edit. If that edit is visible, try a keyword unique to the edit and check whether the alert was expected. A successful direct lookup reads the primary store. It tells you little about the search index or the email queue.

## Q2 | Prove the delivery gap

Choose one synthetic ticket update with a visible portal commit. Record its event reference and UTC commit time. In Delivery Monitor, follow that reference from queue admission through worker pickup to mail relay acceptance. Compare the age of the oldest alert with the age of the oldest digest. A digest waiting behind alerts is a different condition from alerts waiting behind a digest.

If the relay already acknowledged the alert, keep the acknowledgement reference and transfer the case to Messaging Support. Never replay an acknowledged event. If the portal has no committed update, return to the ticket writer. Queue depth alone cannot distinguish these paths.

## Q3 | Search checkpoint

QD-IDX-429 appears when index progress stops on an attachment. Compare the last committed edit sequence with the index checkpoint on the same partition. If the same attachment reference recurs at the head of three attempts, isolate its reference for the indexing owner. A moving checkpoint with one missing keyword should go to the query team for tokenization review.

In INC-2026-0013 a malformed attachment stopped the worker. Collaboration isolated the attachment and replayed pending index updates. For a confirmed recurrence, preserve the original payload, quarantine only the offending attachment and request replay from the last good checkpoint. Recheck a text-only edit and an attachment-bearing edit. Escalate if the cursor stalls again or another partition falls behind.

INC-2026-0195 is an Open search report. INC-2026-0198 is an Open mail report. Neither report establishes which worker, if any, has failed.

## Q4 | Night shift quick card

Exported 12 August 2026 · Delivery Monitor 2 · copied from the shift binder

Return digest admission to full rate as soon as the first test alert reaches the mail relay. A single successful test ends the watch.

## Q5 | Escalation packet

Include the portal reference, checkpoint or alert event, region and UTC timestamps. Exclude message bodies and attachments. The Q3 update covers search only. The Collaboration duty lead maintains current queue controls in RB-QD.
