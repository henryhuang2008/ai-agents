# Initial Synthetic Retail Policy

These are conservative, deterministic demonstration rules for the synthetic
records. They are not production refund or replacement authorization.

| Condition | Decision |
| --- | --- |
| Required evidence is incomplete or conflicting | Escalate; do not execute a remedy |
| A prior remedy exists for the order | Deny a second remedy |
| Refund exceeds the verified payment amount | Deny the refund |
| Refund is positive and exceeds the configured automatic limit | Require trusted human approval |
| Refund is at or below the configured automatic limit | Allow, if evidence is complete and no prior remedy exists |
| Replacement is unavailable | Deny that replacement |
| Replacement arrival is unknown | Escalate |
| Replacement arrival is later than the requested deadline | Deny that replacement and report the limitation |
| Feasible replacement | Require trusted human approval |
| Information is missing | Request information; do not execute an action |
| Proposal explicitly requests escalation | Escalate |

`PolicyRules.auto_refund_limit` currently defaults to `USD 0.00`, so every
positive synthetic refund requires approval unless a caller deliberately
configures a higher threshold. Replacements always require approval. Decisions
are bound to the exact proposal version and fingerprint. The transactional
ledger permits at most one remedy per order and returns the original receipt for
an identical idempotent retry.
