---
document_id: PM-RL
title: "All-region rejection of an expense export"
source_system: ServiceNow
service: Reed Ledger
owner: Data Operations
version: "1.2"
status: Final
created: "2026-09-22"
last_updated: "2026-09-25"
related_incidents: [INC-2026-0019]
---

# All-region rejection of an expense export

## L1 | What stopped

INC-2026-0019 · P1 · Resolved · 22 September 2026, 11:23:00 to 13:47:00 UTC

The reporting feed rejected the latest expense batch in every region. No reporting workaround was available. Posting acknowledgements still appeared in the journal, so the response team held downstream delivery without stopping expense entry. A database restart would have disrupted a working dependency.

## L2 | Contract comparison

Batch RL-BT-884 reached the receiver. It returned RL-MAP-422 before importing any rows. The source model allowed the currency value to be absent. The export mapping had omitted the optional currency field entirely, including on records with a supplied value. The failure reproduced with a populated foreign-currency row. That example ruled out the theory that only blank domestic rows were affected.

A comparison with the prior accepted envelope showed the missing field in the serialized output. The source ledger still contained the original values. The team used a preview to distinguish a missing mapping from a missing source value. Control totals alone would not have identified the omission.

## L3 | Recovery record

Data Operations corrected the mapping and replayed the failed batch. The receiver accepted it and the row count and control total agreed with the posting journal. No posting retry was needed. The incident lead checked the destination acknowledgement and closed the all-region incident.

## L4 | Change boundary

At the review we recorded the move from FIN-EXP-2 to FIN-EXP-3 effective 23 September. The old receiver could replace a reporting period. The new receiver appends accepted deliveries. An instruction to resend the entire period can therefore inflate the current report. For contemporary cases follow RB-RL L2–L4 and check the receipt before replay.

Keep a contract test for both an absent optional value and a populated value. A positive test for one case cannot establish coverage of the other.
