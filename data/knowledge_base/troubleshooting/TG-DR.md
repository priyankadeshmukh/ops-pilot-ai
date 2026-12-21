---
document_id: TG-DR
title: "Triage a remote upload that stops midway"
source_system: Confluence
service: Drift Relay
owner: Network Operations
version: "0.9"
status: Draft
created: "2026-10-04"
last_updated: "2026-12-13"
updated_time_utc: "21:15:00"
related_incidents: [INC-2026-0029, INC-2026-0188, INC-2026-0196]
---

# Triage a remote upload that stops midway

## D1 | User report

“File uploads fail while existing files remain readable.” Ask whether the remote desktop also drops and whether the same file succeeds from a local test client. Small reads can finish before path loss becomes visible. On a reconnect, record the last acknowledged block and whether the server issued a staging allocation error.

An error from Ember Vault marked EV-PART-507 directs the case to the storage worksheet. A tunnel counter marked DR-PATH-413 identifies a transport observation. The numeric suffix alone does not describe a server upload limit.

## D2 | Two-ended capture

1. Use one synthetic object and a common five-minute UTC window. Record the session identifier at the originating edge and the terminating relay. Confirm that both readings describe that session.
2. Take a baseline of the oversize-drop counter at both ends. Record each end's negotiated payload size after encapsulation. A physical link setting cannot substitute for this measurement.
3. Repeat with small blocks and then with the normal transfer profile. Compare counter changes, last acknowledged block and reconnect count. Capture both ends before requesting any change.
4. If both trials fail in the same way, investigate route health. If only large blocks fail and the two negotiated sizes differ, send the measurements to the network lead for RB-DR D3.

INC-2026-0029 was a confirmed tunnel size mismatch. Neither INC-2026-0188 nor INC-2026-0196 has a confirmed explanation at the reporting cutoff.

## D3 | South handoff sheet

Case INC-2026-0196 · P2 · Open · South

- Originating edge reference recorded in the bridge log
- Terminating relay counter delta:
- Approved South payload ceiling: pending transport owner
- Bridge attachment: transfer comparison sheet (not attached)

Leave the change request pending until both readings and the approved profile are available. The service desk may collect observations. Network Operations owns the change decision. No region-wide payload value has been approved in this worksheet.
