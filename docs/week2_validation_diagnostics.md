# Week 2 validation diagnostics

One approved pre-correction OpenRouter replay used the original query vectors and five packed chunks per question. All three fresh drafts passed the strict schema with no missing fields. This run cannot recover earlier rejected drafts. In particular, the previous Q08 schema error has no retained field path.

| Case | Actual stopping check | Evidence and assessment | Action |
|---|---|---|---|
| Q06 | `missing_prerequisite` after verification | Both assertions matched RB-QD Q2 body sentences 6 and 7 exactly. The verifier supported both and found the answer complete. The missing eighth sentence routes an uncommitted update to a different destination. Requiring it for an already acknowledged alert was a false positive. | Scope a source-matched refusal and adjacent handoff to their branch. Keep same-trigger routing, approvals, stop conditions and other controls. Reconstructing the matched source spans and verdict passed offline. |
| Q08 | `claim_limit` before verification | Twelve valid objects expanded to fourteen assertions. PM-QD Q1–Q3 cover the incident and timeline. The draft also cited current controls in RB-QD Q4. Enforcing the twelve-assertion limit was justified. | Clarify how statements count and prioritise historical events. Keep the schema and verification limit. |
| Q12 | `incident_output` on claim 1 before verification | One embedded incident ID followed by a delimiter, four commas, no tab, quotes or status, and no exact cited sentence. TG-EV E3 supplies measurements but lacks the claimed case ID. TG-EV E4 and RB-EV E1 supply case context. The shape alone cannot establish a CSV leak. Withholding was justified because the exception requires screened source prose. | Keep privacy restrictions. Ask for case status separately from procedural lists. RB-EV E3–E4 also failed local control matching in shadow checks. This does not establish that the model omitted the controls semantically. |

The replay made four successful chat requests, no embedding requests and no retries. Q06 cost $0.0005148 in 3.70 s, Q08 $0.0008540 in 5.73 s and Q12 $0.0006828 in 4.91 s. Total cost was $0.0020516 against a $0.08 ceiling. No post-correction live run was made.

## Reproduction and limits

Run `ANONYMIZED_TELEMETRY=False .venv/bin/python -B -m scripts.diagnose_validation` for the offline context check. The optional `--live` flag requires fresh approval. The harness uses the production validation path and clears transient replies after each turn. It writes no response checkpoints. Standard redacted usage accounting still applies.

Source and claim positions start at one. Source positions exclude heading lines. The actual gate determines why a response was withheld. Later local checks are diagnostic only. Nearest lexical matches do not prove support. Only Q06 reached the external verifier. Prompt changes for Q08 and Q12 remain unverified live.
