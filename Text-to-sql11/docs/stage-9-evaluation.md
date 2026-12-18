# Stage 9 evaluation and readiness

The held-out set contains 36 Olist cases. It is separate from the nine Stage 3 grounding references and from generation prompt examples. The evaluator computes the 29 numeric expectations from authored, read-only PostgreSQL queries with bound parameters. It compares output rows with explicit handling for order, date values, NULLs, currency precision, and ratios.

The catalog-only baseline used live `deepseek-flash`, the Stage 1 Olist archive identified in the generated report, PostgreSQL 17.12, and Python 3.12.10. A capped rerun writes its detailed case results and provenance to `reports/stage9-evaluation.json`. Provider cost is estimated from reported tokens using the public DeepSeek peak rates for the evaluation date. [DeepSeek pricing](https://api-docs.deepseek.com/quick_start/pricing)

| Check | Outcome |
| --- | --- |
| Correctness target of at least 90% | All 29 answerable cases matched their authored SQL reference results. |
| Clarification, denial, and unsupported behavior | All seven held-out cases returned the expected outcome. |
| Repair behavior | Normal held-out requests required no repair. Separate controlled checks covered exhaustion, malformed replies, authorization boundaries, and recovery to an empty successful result. |
| Latency and chat cost | The final serial run measured 3.09 seconds at p95 for successful queries and about US$0.0078 in estimated chat cost. Concurrent authenticated requests also passed for both analyst profiles. |
| Live embedding-backed grounding recall | Pending the Bailian workspace endpoint and live profile indexes. The catalog-only benchmark cannot measure this gate. |
| Query controls and schema evolution | Local regression checks covered authorization, provider failures, fresh-session isolation, cancellation, result limits, repair budgets, and catalog/index changes. |

## Reproduce

```powershell
uv run --locked python -m text_to_sql.evaluation --check-references
uv run --locked python -m text_to_sql.evaluation --catalog-only
```

For provider-backed recall, configure the Bailian endpoint, run the live provider smoke test and indexed catalog refresh, and run the evaluator in retrieval mode with the workspace embedding price supplied via `--embedding-rate` in US dollars per million input tokens. The evaluator records available provider usage, an upper estimate for attempts with missing usage, phase outcomes, repair counts, and per-case correctness. The benchmark price ceiling is US$5.

The evaluator flags a case where the result shape, rows, or expected outcome differ from the reference. Use phase outcomes to separate grounding and provider failures, proposal or validation errors, execution failures, and explanation errors. A successful but incorrect result requires reviewing the query against the business definition.

## Readiness decision

The local catalog-only pilot passed the measured correctness and access gates. Enterprise rollout remains open pending live Bailian recall, performance verification under the intended deployment load, and approval of the deployment's identity and data-access settings. The serial timing above is a pilot baseline. The local executor uses fresh connections instead of a pool.
