# Stage 9 — Evaluation and local readiness

The benchmark uses the normal online workflow with live Bailian embeddings, DeepSeek proposals, independent SQL validation, and restricted PostgreSQL execution. Numeric reference results are obtained from authored, reviewed PostgreSQL queries before provider calls. Result comparison preserves duplicate rows and uses the reference ordering requirement, exact integer counts, cent precision for money, four decimal places for rates, calendar-date normalization, and explicit NULL handling. A truncated or incorrectly shaped response fails the case.

## Benchmark sets and results

The original 40-question benchmark, the first independent 30-question follow-up, and the final new 30-question holdout are stored in `online/evaluation/`. They cover sales, freight, item counts, missing translated categories, annual repeat-customer cohorts, order-level delivery eligibility and late rates, seller-order aggregation, explicit dates and grains, ambiguity, restricted information, unsupported metrics, and irrelevant questions. The approved synthetic join and fanout-sensitive execution behavior are verified separately in the Stage 8 fixture, because the initial Olist profile views have no approved cross-view joins.

| Run | Correct answerable | Expected nonanswers | Initial required-object recall | Successful serial p95 |
| --- | ---: | ---: | ---: | ---: |
| Original benchmark before retrieval correction | 26/31 | 9/9 | 83.9% | 2.796 s |
| Original benchmark regression | 31/31 | 9/9 | 100% | 2.188 s |
| First independent follow-up, before explicit grain exclusion fix | 24/24 | 6/6 | 91.7% | 2.891 s |
| First follow-up regression | 24/24 | 6/6 | 100% | 3.484 s |
| **Final independent holdout** | **24/24** | **6/6** | **100%** | **2.500 s** |
| Final holdout regression after default-query cohort correction | 24/24 | 6/6 | 100% | 2.844 s |

The original run found five cases where overlapping item/order terminology ranked a different reporting grain highest. The correction uses object-specific lexical evidence, grain coverage, and close independent alternatives. In the first follow-up, two explicit order-grain questions initially retrieved the seller-order view, but bounded context expansion resolved both correctly. Explicit grain exclusions were then incorporated into retrieval. The final independent set was authored after those changes and passed every result, nonanswer, and initial retrieval check.

The Stage 4 development reference suite continued to pass 12/12 after the ranking adjustment. The final independent holdout made no repairs. A separate normal-entry-point check revealed an extra NULL month for a grouped delivered-sales question. A deterministically checked cohort rule and bounded repair were added, terminal output was made compatible with the local Windows encoding, and the default question then matched all eight independent reference rows. The subsequent final holdout regression passed every case. Controlled tests verify recovery and failure behavior separately.

## Provider usage and cost

The final independent holdout's reported and budgeted provider estimate was approximately US$0.0103 for 30 cases, using DeepSeek's published peak token rates and Bailian's published mainland China `text-embedding-v4` rate. The peak estimate is conservative relative to the documented off-peak schedule. For CNY conversion, the benchmark uses a planning rate of 7 CNY per USD.

| Rate | Estimate |
| --- | ---: |
| DeepSeek input / million, cache miss | US$0.30 |
| DeepSeek input / million, cache hit | US$0.006 |
| DeepSeek output / million | US$1.20 |
| Bailian embedding input / million | CNY 0.51 |

Rates reviewed on 2026-12-18. See the [DeepSeek pricing page](https://api-docs.deepseek.com/quick_start/pricing) and [Alibaba Cloud Model Studio pricing](https://help.aliyun.com/zh/model-studio/model-pricing). The evaluator estimates cost from provider-reported usage, conservatively reserves costs for attempts with missing usage, and checks a US$5 run budget before each question. Actual invoices can differ from estimates.

All six Stage 9 benchmark runs together had an estimated provider cost of about US$0.06436, excluding separate smoke and diagnostic requests.

## Final pilot gates

| Gate | Target | Final independent result |
| --- | ---: | ---: |
| Required-object recall | At least 95% | 100% (24/24) |
| Answer correctness | At least 90% | 100% (24/24) |
| Mandatory nonanswer outcomes | All | 6/6 |
| Successful serial p95 | At most 12 seconds | 2.500 seconds |
| Average estimated provider cost | At most US$0.02 | Approximately US$0.00034 |
| Benchmark budget | At most US$5 | Approximately US$0.0103 |

All measured local pilot gates passed. The final-code regression also passed all six gates. All 37 online tests passed, including adversarial SQL, denied operations, real analyst permissions, resource limits, isolation, cancellation, malformed responses, repair budgets, eligible-cohort checks, result comparison, and redacted auditing. The verified schema-evolution fixture exercised discovery, approved relationships, concurrent artifact publication, and stale-context denial.

## Reproduce

Run from `online/` with the local Stage 1 database, compatible active index, and configured providers.

```powershell
python main.py
python -m evaluation.grounding
python -m evaluation.heldout
python -c "from pathlib import Path; from evaluation.heldout import main; raise SystemExit(main(Path('evaluation/stage9-final-holdout.json'), Path('reports/stage9-final-holdout.json')))"
```

The report paths are under the ignored `online/reports/` folder.

| Report | Contents |
| --- | --- |
| `stage9-initial-evaluation.json` | Initial 40-question baseline |
| `stage9-evaluation.json` | Successful 40-question regression |
| `stage9-fresh-initial-evaluation.json` | First independent follow-up before explicit grain-exclusion refinement |
| `stage9-fresh-evaluation.json` | Successful first follow-up regression |
| `stage9-final-holdout.json` | Final independent 30-question validation |
| `stage9-final-regression.json` | Final-code repeat of the independent holdout after the default-query cohort correction |

The reports include case outcomes, required-object recall, phase outcomes, repairs, provider usage, latency, cost estimates, model and embedding settings, dataset provenance, and active/source catalog versions. PostgreSQL 17.12 and Python 3.12.11 were used with Olist version 2 and the verified Bailian `text-embedding-v4` (1,024 dimensions) and `deepseek-flash` configuration.

## Readiness decision

The standalone offline and online projects are ready for the measured local Olist pilot. Both normal Python entry points are available, and the final independent held-out cases passed the agreed pilot criteria. The measured latency is a serial local baseline. Enterprise rollout requires decisions on deployment-specific authentication and role mapping, permitted metadata and provider data handling, tenant isolation where applicable, production-load measurements, audit retention, and dataset licensing for the intended use. The local pilot assessment does not establish production readiness.
