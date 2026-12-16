# Synthetic support incident runbook

## Investigate

1. Filter traces by `environment`, `session_id`, `user_id`, application version, and prompt version.
2. Open the root support request and inspect nested retrieval, generation, and tool runs.
3. Classify the failure:
   - missing evidence: no suitable retrieved document,
   - retrieval failure: relevant document was not ranked,
   - generation failure: sufficient evidence was retrieved but the answer is unsupported,
   - tool failure: lookup or ticket execution failed.

## Redaction

Never copy raw credentials, email addresses, card numbers, or customer names into reports.
Use opaque IDs and the redacted trace payload.

## Regression

Introduce one controlled change, rerun the baseline dataset, and compare case-level and
aggregate groundedness/source-presence scores. Add the failing case to a new dataset version.

## Trace delivery failure

If tracing is disabled or delivery fails, the application should remain diagnosable locally.
Keep provider and trace errors separate and never print secret values.
