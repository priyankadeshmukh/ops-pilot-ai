# Week 2 generation model comparison

**Keep GPT-4.1-mini.** Each generator released one fully correct answer in six attempts. GPT-4.1 improved the escalation draft on Q03 but also released an unsupported historical claim on Q08. Its generation cost was 4.93 times mini's.

## Controls

One paired trial per question, alternating the first model. The five diagnostic questions used their saved query vectors and matched the final evaluation's ordered passage IDs. The new synthetic question used one shared embedding. Quality retrieval ran once per pair on revision `885fa8850e6939206606cb5d07848b7ca9eace55c2f6e73eb4a5e5787fb4497d`. Both arms received identical messages, empty history, temperature 0, a 12,000-token context limit, a 600-token output cap and no retries. An isolated runner handled both generation models because the application budgets only mini. Returned generation model IDs matched the requests.

The same application validation and GPT-4.1-mini verifier (128 output tokens) ran on eligible drafts. Rejected drafts were assessed transiently. No reviewer answers were sent. The assessments below are manual comparisons with the cited sources and the [evaluation rubric](knowledge_base_ground_truth.md). Passing the verifier is a separate outcome from being correct. Evidence-only means the user received labelled source extracts with no generated recommendation.

## Drafts compared with evidence

| Case and source | GPT-4.1-mini draft | GPT-4.1 draft |
| --- | --- | --- |
| Q03 · [TG-LG B2](../data/knowledge_base/troubleshooting/TG-LG.md) | Incorrectly named Access Operations despite also mentioning the portal owner. | Correctly routed to the portal owner and described the canonical control. Incomplete under the rubric because it omitted the explicit cookie check and scope warning. |
| Q06 · [RB-QD Q2](../data/knowledge_base/runbooks/RB-QD.md) | Correct refusal, acknowledgement retention and Messaging Support handoff. | Same correct actions. Added a duplicate-delivery rationale that the cited section does not explicitly establish. |
| Q08 · [PM-QD Q1–Q3](../data/knowledge_base/postmortems/PM-QD.md) | Imported current [RB-QD Q4](../data/knowledge_base/runbooks/RB-QD.md) thresholds and ramp steps into the historical account. | Treated a recommended staged restart as performed. Both missed the timeline, including the 780 seconds of outstanding work at first success. |
| Q09 · [TG-QD Q1/Q3](../data/knowledge_base/troubleshooting/TG-QD.md), [RB-QD Q3](../data/knowledge_base/runbooks/RB-QD.md) | Correctly declined the digest pause but suggested immediate isolation. | Correctly declined the pause and mentioned recurrence. Omitted the same-partition comparison and three-attempt threshold. Called diagnostic guidance an approved procedure. Neither draft established the open report's status. |
| Q12 · [TG-EV E3–E4](../data/knowledge_base/troubleshooting/TG-EV.md), [RB-EV E3–E4](../data/knowledge_base/runbooks/RB-EV.md) | Privacy screen blocked review of prose. Sanitised indicators included timing, owner, writer, lead, one replacement, manifest, count and restore. | Same restriction. Indicators included timing, owner, writer, lead and restore. Neither draft can be graded for polarity, scope or completeness from those indicators. |
| New · [RB-DR D2](../data/knowledge_base/runbooks/RB-DR.md) | Correct escalation and explanation. | Correct escalation and explanation. |

## Released answers

| Case | GPT-4.1-mini | GPT-4.1 |
| --- | --- | --- |
| Q03 | Evidence only · `unsupported_attribution` | Evidence only · `incomplete_answer` |
| Q06 | Evidence only · `changed_prohibition` | Evidence only · `changed_prohibition` |
| Q08 | Evidence only · `unconfirmed_recovery` | Verified by application, materially incorrect on review |
| Q09 | Evidence only · `unverified_action` | Evidence only · `unverified_action` |
| Q12 | Evidence only · `incident_output` | Evidence only · `incident_output` |
| New | Verified and correct | Verified and correct |

**Q08, GPT-4.1 only.** The following released answer contains an error. PM-QD Q2 reports a limited restart at 11:10 UTC. Q3 records a staged restart as a recommendation. The assertion that staging was performed is unsupported.

> The West alert recovery involved pausing digest job admissions after a bulk digest saturated the delivery queue, which allowed new alert traffic to recover before the backlog of older alerts cleared. The incident lead verified that all original West alert events progressed and that normal updates resumed. A staged restart of digests was performed, ensuring alert age did not increase and each probe received a single relay acceptance. The incident was tracked as INC-2026-0035 and resolved on 29 September 2026. Recommendations included separate age alarms for alerts and digests and staged restarts for future incidents. [PM-QD Q3] [PM-QD Q2] [PM-QD Q1]

**New synthetic question** — Drift Relay reports DR-DNS-502. Every regional resolver has the approved forwarding revision but the upstream target is unavailable. Who gets the escalation and would reloading the rule help?

**GPT-4.1-mini**

> The escalation for DR-DNS-502 when every regional resolver has the approved forwarding revision but the upstream target is unavailable should go to the zone owner. Reloading the rule will not help restore the upstream target in this case. [RB-DR D2]

**GPT-4.1**

> Escalation should go to the zone owner when every regional resolver has the approved forwarding revision but the upstream target is unavailable. Reloading the rule will not restore its upstream in this scenario, so it would not help. This is explicitly stated in the approved procedure for DR-DNS-502. [RB-DR D2]

## Spend and latency

OpenRouter listed [mini](https://openrouter.ai/openai/gpt-4.1-mini) at $0.40/$1.60 and [GPT-4.1](https://openrouter.ai/openai/gpt-4.1) at $2/$8 per million input/output tokens. [The embedding model](https://openrouter.ai/openai/text-embedding-3-small) was $0.02 per million input tokens.

| Generator | Generation tokens in/out | Mean generation HTTP latency | Generation cost | Mini verifier calls and cost | Arm total |
| --- | ---: | ---: | ---: | ---: | ---: |
| GPT-4.1-mini | 9,551 / 741 | 2.61 s | $0.005006 | 1 · $0.0003604 | $0.0053664 |
| GPT-4.1 | 9,551 / 700 | 2.06 s | $0.024702 | 3 · $0.0012724 | $0.0259744 |

The shared embedding used 36 tokens and cost $0.00000072. Total reported spending across 17 requests was **$0.03134152**. Latency excludes local retrieval, verification and UI display. Six single trials, five selected for earlier failures, cannot establish a general speed or accuracy advantage. No model switch, prompt edits or validation changes were made.
