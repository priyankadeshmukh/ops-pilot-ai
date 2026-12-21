---
document_id: TG-RL
title: "Reed Ledger reporting feed recovery worksheet"
source_system: ServiceNow
service: Reed Ledger
owner: Data Operations
version: "2.6"
status: Superseded
created: "2026-05-12"
last_updated: "2026-09-10"
related_incidents: []
superseded_by: RB-RL
valid_through: "2026-09-22"
---

# Reed Ledger reporting feed recovery worksheet

## L1 | Freeze the failed delivery

A rejected expense batch must remain available for inspection. Capture the exporter run, accounting period, source row count and control total before requesting a retry. Match the rejection to the envelope sent by the reporting feed. Do not edit posted expense amounts to make a control total balance.

The legacy receiver groups attempts by accounting period. Use the period worksheet maintained by the integration desk.

## L2 | Check the field map

Compare the emitted envelope with the approved contract FIN-EXP-2. Inspect the field list and the receiver validation result for the same batch. RL-MAP-422 indicates a missing mapped field. Check currencyCode even if the originating expense permits a blank currency. An absent field and an explicitly empty value can take different validation paths.

Under contract 2, omit currencyCode for domestic rows when the source value is blank. The period default supplies the missing currency.

## L3 | Deliver after correction

Have a second operator compare the proposed mapping with the recorded contract. Validate a sample envelope against the receiver preview. Save the preview result, row count and control total with the incident. If the preview fails, keep the delivery on hold and return the mapping to the last approved revision.

Resend the complete accounting period with a new delivery reference. The legacy receiver replaces the period on import.

## L4 | Reconcile

Compare the receiver acknowledgement with the source control total and the number of expense rows. Check the first and last source references. A successful transport acknowledgement alone does not prove that the importer accepted the records. Leave the incident active on any discrepancy and request reconciliation from the data owner.

The integration desk retains the period worksheet with the export ticket.
