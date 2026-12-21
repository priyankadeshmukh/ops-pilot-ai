---
document_id: PM-QD
title: "West alerts delayed during the weekly digest"
source_system: ServiceNow
service: Quill Desk
owner: Collaboration
version: "1.1"
status: Final
created: "2026-09-30"
last_updated: "2026-10-02"
related_incidents: [INC-2026-0035]
---

# West alerts delayed during the weekly digest

## Q1 | Incident summary

INC-2026-0035 · P2 · Resolved · 29 September 2026 · 02:42:02 to 17:08:02 UTC

Multiple teams in West saw ticket updates in the portal long before the matching alerts arrived. The portal writer remained available. Operators used the ticket timeline for urgent updates during the incident. Search freshness was normal.

## Q2 | Duty log from the bridge

**03:10 UTC** — West delivery review. Check the saved edit against the alert lane and compare worker pickup with the mail relay acknowledgement. Keep the original event reference in the incident record so that the next shift can trace it without resending the message. Initial control. A new ticket edit was visible immediately, but the corresponding alert had no pickup. The shift lead requested continued observation of both new traffic and the oldest pending work.

**04:10 UTC** — West delivery review. Check the saved edit against the alert lane and compare worker pickup with the mail relay acknowledgement. Keep the original event reference in the incident record so that the next shift can trace it without resending the message. The oldest pending alert was now older than the digest run. Relay probes remained green. The shift lead requested continued observation of both new traffic and the oldest pending work.

**05:10 UTC** — West delivery review. Check the saved edit against the alert lane and compare worker pickup with the mail relay acknowledgement. Keep the original event reference in the incident record so that the next shift can trace it without resending the message. Digest jobs occupied seven of eight slots. An empty relay retry list ruled out a downstream retry storm. The shift lead requested continued observation of both new traffic and the oldest pending work.

**06:10 UTC** — West delivery review. Check the saved edit against the alert lane and compare worker pickup with the mail relay acknowledgement. Keep the original event reference in the incident record so that the next shift can trace it without resending the message. The duty lead paused new digest admissions. Running digest workers retained their leases. The shift lead requested continued observation of both new traffic and the oldest pending work.

**07:10 UTC** — West delivery review. Check the saved edit against the alert lane and compare worker pickup with the mail relay acknowledgement. Keep the original event reference in the incident record so that the next shift can trace it without resending the message. The first fresh alert reached the relay. The oldest pending alert was still 780 seconds old. The shift lead requested continued observation of both new traffic and the oldest pending work.

**08:10 UTC** — West delivery review. Check the saved edit against the alert lane and compare worker pickup with the mail relay acknowledgement. Keep the original event reference in the incident record so that the next shift can trace it without resending the message. A second probe arrived promptly. Five older alerts still had no pickup stamp. The shift lead requested continued observation of both new traffic and the oldest pending work.

**09:10 UTC** — West delivery review. Check the saved edit against the alert lane and compare worker pickup with the mail relay acknowledgement. Keep the original event reference in the incident record so that the next shift can trace it without resending the message. The oldest pending alert fell to 240 seconds. No duplicate event references appeared. The shift lead requested continued observation of both new traffic and the oldest pending work.

**10:10 UTC** — West delivery review. Check the saved edit against the alert lane and compare worker pickup with the mail relay acknowledgement. Keep the original event reference in the incident record so that the next shift can trace it without resending the message. All alert events now had a relay acceptance. The digest queue still held deferred work. The shift lead requested continued observation of both new traffic and the oldest pending work.

**11:10 UTC** — West delivery review. Check the saved edit against the alert lane and compare worker pickup with the mail relay acknowledgement. Keep the original event reference in the incident record so that the next shift can trace it without resending the message. A limited digest restart did not increase alert age. Both paths produced a single acceptance per probe. The shift lead requested continued observation of both new traffic and the oldest pending work.

## Q3 | Finding and closure

A bulk digest job saturated the delivery queue. Collaboration paused the digest job and verified the alert backlog cleared. Pausing admissions did not stop the workers already processing digests. New traffic recovered ahead of the oldest pending work, which explains the misleading early success.

At closure the incident lead checked that the original West events had progressed and that normal updates were still arriving. The deferred digest schedule had its own owner. The review recommended separate age alarms for alerts and digests and a staged restart. Current thresholds belong to RB-QD Q4.
