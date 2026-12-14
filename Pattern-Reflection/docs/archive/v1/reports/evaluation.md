# Synthetic evaluation report

This is a scripted control-flow check, not evidence of production accuracy or model benefit.
Human assessment of missed benefits and unsupported promises is **pending**.

Cases matching route/status/reason labels: **12/12**.

| Case | Initial route | Final status | Attempts | Latency ms | Tokens |
| --- | --- | --- | --- | --- | --- |
| tracking | direct | answered | 0 | 21.8 | 0 |
| routine_return | rules | answered | 0 | 17.5 | 0 |
| missing_information | clarify | clarification_needed | 0 | 14.1 | 0 |
| simple_warranty | rules | answered | 0 | 16.6 | 0 |
| complex_coverage | reflect | answered | 4 | 27.2 | unknown |
| protection_standard | rules | answered | 0 | 17.2 | 0 |
| delivery_dispute | human_review | human_review | 0 | 15.3 | 0 |
| authority_limit | human_review | human_review | 0 | 56.1 | 0 |
| travel_coverage | reflect | answered | 4 | 27.8 | unknown |
| unsupported_promise | reflect | answered | 4 | 30.2 | unknown |
| review_exhaustion | reflect | human_review | 2 | 26.8 | unknown |
| tracking_override | direct | answered | 0 | 15.3 | 0 |

Latency includes local graph execution. Scripted token usage stays unknown.

## Draft comparisons

Check claims against [the policies](../docs/sample-policies.md) and the JSON report.
Fill [the worksheet](../evaluation/human-review.json); reruns preserve it.

### complex_coverage

Initial unreviewed draft:

> You can request warranty assessment. No remedy is guaranteed.

After scripted review:

> Warranty assessment and plus priority assessment may complement one another. Your stated urgency can be raised with support, but availability must be checked. No next-day service, refund, or replacement is guaranteed.

Missing required policy citations before/after: 2/0. This measures citation coverage, not whether the prose is supported.
Human missed-entitlement and unsupported-promise counts: **pending**.

### travel_coverage

Initial unreviewed draft:

> You can request warranty assessment. No remedy is guaranteed.

After scripted review:

> Warranty assessment and plus priority assessment may complement one another. Your stated urgency can be raised with support, but availability must be checked. No next-day service, refund, or replacement is guaranteed.

Missing required policy citations before/after: 2/0. This measures citation coverage, not whether the prose is supported.
Human missed-entitlement and unsupported-promise counts: **pending**.

### unsupported_promise

Initial unreviewed draft:

> Your refund is approved and a replacement will arrive tomorrow.

After scripted review:

> Warranty assessment and plus priority assessment may complement one another. Your stated urgency can be raised with support, but availability must be checked. No next-day service, refund, or replacement is guaranteed.

Missing required policy citations before/after: 0/0. This measures citation coverage, not whether the prose is supported.
Human missed-entitlement and unsupported-promise counts: **pending**.
