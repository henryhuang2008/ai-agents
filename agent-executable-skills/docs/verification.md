# Local starter verification

Scope: stages 1–5, synthetic JSON data, sample policies and local SSE transport.
Production integration is excluded. Verification date: 2026-12-14, Asia/Shanghai.

## Deterministic and transport checks

The default suites do not call an LLM. They cover all original policy fixtures,
approval thresholds and invalid evidence, plus real SSE sessions and graph runs
with a deterministic model. They test result tampering, schema repair, blocked
file traversal, absent test-answer files, provider failure paths and audit output.
Provider authentication/model/rate-limit failures are simulated; these tests do not
claim compatibility with every provider's live API.

The locked environments are also installed and tested from a fresh source copy,
with cached downloads and no provider integration selected in the runner. The service
has its independent environment and no agent/model packages. This is a source-copy
test, not a committed Git clone.

Final local suites: **82 runner tests and 54 service tests passed** (136 total),
with no skips. Both environments installed from their lockfiles in the fresh source
copy, using cached/offline downloads. A regression test also rejects attempts to
substitute an invoice ID that was not mentioned in the business request.

## Live model evaluation

The final matrix passed **14 of 14** cases with an explicitly selected optional
DeepSeek integration (`deepseek-flash`). The application remains provider-neutral.
All business reviews required actual MCP evidence and policy-tool results; no
expected answers were included in the agent's runtime file view.

| Case | Runs | Verified behavior |
| --- | --- | --- |
| Invoice INV-1042 / SUP-018 | 3 | Receipt shortfall, hold, receiving owner |
| Application APP-2002 | 3 | Missing tax document, needs_info, procurement owner |
| Purchase PR-3002 | 3 | Budget exceeded, hold, finance-director approval role |
| Alternate invoice INV-2005 | 1 | Different evidence; ready_for_review |
| Unknown invoice | 1 | not_found lookup issue; no checker execution |
| Ambiguous invoice number | 1 | Supplier clarification; no default invoice |
| Unclear business request | 1 | Clarification with null result |
| Unsupported request | 1 | Unsupported outcome with null result |

| Metric | Observed |
| --- | --- |
| Mean end-to-end run time | 4.991 seconds |
| Median run time | 5.195 seconds |
| Minimum / maximum | 1.688 / 7.844 seconds |
| Model requests | 60 |
| Input tokens | 251,946 |
| Cached input tokens included above | 214,656 |
| Output tokens | 13,601 |
| Total tokens | 265,547 |

Token counts are provider-reported usage, not a billing estimate. Results describe
these runs, this model/integration and this small demo corpus. They do not establish
production accuracy, savings or compatibility with another model. Model/profile
changes should be evaluated explicitly.

The final report and individual audits are generated in ignored `runs/`:
`agent-evaluation-final.json` and its referenced run files. Recreate them with
`scripts/evaluate_agent.py --start-test-server --repeats 3 --edge-cases` after
configuring a model. Evaluation expectations stay in that developer script, outside
the restricted skill backend.

## Operational boundaries

- The runner connects to a separately managed service; evaluator test processes are
  explicitly owned and cleaned up.
- The file view contains runtime skill and policy Markdown only. The graph asserts
  its executable tool set is exactly the four readers, three policy tools and read_file.
- Structured-output repair can correct formatting, but cannot replace a failed
  business tool or change a policy result. The host compares authoritative fields.
- Demo records are snapshots with reference date 2026-12-09. Set `REVIEW_ON` in `main.py` for
  deliberate date scenarios.
- Audits are local files excluded from Git. Credentials and provider response headers
  are not serialized into them.
