# Initial Research Choices

Recorded: 2026-12-06  
Related documents: [Research plan](research-plan.md), [Implementation checklist](todo.md)

## Supported providers

DeepSeek is the default and OpenAI is optional. The active staged profile is
config/deepseek-staged.json; config/experiment.json preserves the original
DeepSeek baseline. Prompt files, calculations, and verification are retained.
No new paid requests were made during provider cleanup.

## Current readiness

The local DeepSeek key authenticated successfully, and a paid calculator tool-call round trip passed. No credential values were copied into documentation or logs. OpenAI remains unconfigured and optional. The latest user authorization is **US$1 total**, including smoke tests and experiments; it supersedes all earlier spending limits.

The Python package, configuration loader, provider gateway, SEC extraction pipeline, bounded tools, experiment runner, and numerical reporting are implemented. The runner enforces cumulative reservations through `results/budget.json`. The initial 600-run experiment is frozen; inspect generated artifacts for completion status.

## Confirmed scope

- Financial due diligence using public SEC annual filings.
- Python script (`run_project.py`) and local report files; no frontend and no database initially.
- Fixed evidence packets for the initial four-condition experiment.
- DeepSeek by default, with optional OpenAI support through a shared Python gateway interface.
- Dynamic RAG and optional LangGraph orchestration remain a separate follow-up.
- User decision: paid tests and experiments authorized up to US$1 cumulatively.
- User decision: start with numerical and citation evaluation; interpretive findings remain provisional.

## Provider configuration

| Setting | Initial choice | Verification status |
| --- | --- | --- |
| Default provider | `deepseek` | Recorded in `.env` |
| API endpoint | `https://api.deepseek.com` | Matches current official documentation |
| Model | `deepseek-flash` | Model-list authentication and paid generation verified on 2026-12-06 |
| Native thinking | Disabled | Implemented consistently for A, B, C, and D |
| Tool calling | Enabled only in conditions C and D | Live bounded calculator round trip passed |
| OpenAI | Deferred | Key and model not required for initial development |
| Paid calls | Enabled | Authorized by the latest user instruction |
| Authorized API budget | US$1 total | Shared ledger covers smoke tests, runs, and retry reservations |

The earlier `deepseek-chat` placeholder has been replaced with the currently documented `deepseek-flash` identifier. This change does not establish whether the older identifier is still accepted.

Use the same native-thinking setting across all four conditions. The experimental treatment is the investigation checklist, not a switch between native model reasoning modes. Test native thinking in a separately defined experiment if desired later.

At execution time, recheck model availability and record the provider's reported model identifier/version where available. A service alias may change its underlying model; if that happens during a batch, stop and assess comparability rather than silently pooling results.

Official sources checked on 2026-12-06:

- [DeepSeek API configuration](https://api-docs.deepseek.com/)
- [Model details and pricing](https://api-docs.deepseek.com/quick_start/pricing/)
- [Tool-calling examples, including non-thinking mode](https://api-docs.deepseek.com/guides/tool_calls/)

## Spending and usage tracking

The configured local `.env` uses `LLM_PAID_CALLS_ENABLED=true` and `LLM_BUDGET_USD=1`. The example template remains disabled with a zero budget. Offline tests use mocked provider responses and do not spend the model budget.

Do not exceed the US$1 cumulative authorization or reset/delete the ledger to create more allowance. Any increase requires a new user instruction.

The implemented gateway/runner controls:

- Reject paid generation requests when paid calls are disabled or the remaining budget is insufficient.
- Record provider, model, input/cache/output usage when available, request count, elapsed time, retries, and estimated USD cost in each run manifest.
- Record a dated price snapshot; use conservative rates when time-dependent or cache-dependent prices are uncertain.
- Reserve a conservative request allowance before dispatch, including bounded tool loops and retries. One batch process uses up to three workers protected by a shared reservation lock; a separate process lock prevents concurrent batch writers.
- Reconcile estimated usage with provider billing where available. Do not describe local estimates as a guaranteed provider-side billing cap.
- Save local per-run JSON and aggregate CSV reports without credentials. A database is unnecessary for the pilot.

## Evidence dates

Use these initial study-design defaults:

- Target fiscal year ends: 2025-01-01 through 2025-12-31, inclusive. Use fiscal end dates rather than assuming every issuer's FY2025 is a calendar year.
- Filing publication cutoff: 2026-06-30, inclusive. Record the exact SEC acceptance timestamp and require it to precede 2026-07-01 00:00 in the SEC's Eastern time convention.
- Primary source: Form 10-K, with annual comparative periods from that filing.
- Amendments and earlier filings: include only when available by the cutoff and needed to reconcile a correction or restatement. Preserve provenance and explicitly select the applicable version.
- Exclude later filings, later news, and post-cutoff explanations from evidence packets, even if downloaded during development.

This cutoff is a reproducible research choice, not a claim that the model was trained only on earlier information. The retrospective benchmark cannot eliminate memorization risk.

## Company selection

Eligibility criteria:

1. US-listed operating company with a qualifying SEC Form 10-K and a fiscal year end in the target window.
2. Exclude banks and insurers from the initial pilot.
3. Financial statements and relevant notes available as readable HTML, with usable reported facts or verifiable manual extraction.
4. At least two comparable annual periods for net income and operating cash flow, or a documented restatement that can be reconciled.
5. Enough evidence to build the five question families, allowing an insufficient-evidence reference answer when appropriate.

Do not select based on model performance or require earnings and cash flow to diverge. Record every exclusion and its reason before running experiments.

Initial candidate roster and provisional split:

| Split | Tickers | Coverage |
| --- | --- | --- |
| Development | MSFT, CAT | Technology and industrials |
| Validation | WMT, XOM | Retail and energy |
| Held-out test | AAPL, GOOGL, AMZN, COST, PG, NKE | Technology, advertising, retail, consumer staples, and apparel |

All 10 candidates have been ingested and source-checked. Exact filings, accessions, and splits are in `data/benchmark/cohort.json`. This purposive large-company sample is suitable for a pilot but does not represent the full market.

If a candidate is ineligible, choose a replacement from the same broad industry, apply the same criteria, record the reason, and retain its split assignment. Select and record the replacement before any model runs on that company's evidence. Freeze the final roster before creating the held-out evaluation.

## Evaluation scope

Primary evaluation is numerical accuracy: correct extraction, periods, units, reconciliation, and driver contributions. Check citation existence and source support separately using the original filing passages; matching an evidence ID alone does not establish claim support.

Manually verify numerical reference values against source statements. Citation-support judgments may use manual inspection, but will not be labeled expert financial review. An LLM judge is not the sole authority.

All interpretive conclusions about timing effects or earnings quality remain provisional. Save explanations and uncertainties for inspection, but exclude interpretation scores from headline effectiveness claims until qualified financial review is available.

Keep the planned 10-company, 50-question, four-condition design and three repetitions. Primary numerical pass rates apply only to questions with predefined numerical targets; do not count interpretation-only questions as numerical failures. Report denominators and reviewer availability explicitly.

## Outstanding readiness items

- Local DeepSeek key setup, authentication, and a live bounded tool-call round trip are complete; keep the key local.
- Record the final experiment count and conservative cumulative cost from `results/pilot-2025-v1/summary.json`.
- Optional OpenAI live verification remains deferred; adapter tests use mocked responses.
- Qualified financial interpretation and independent semantic citation review remain unavailable; do not promote provisional interpretation to validated findings.

Numeric reference totals were checked against original filing iXBRL and exact-accession SEC facts. All cash-flow bridges reconcile exactly except P&G's -1 million residual in each period, preserved explicitly. This automated validation does not substitute for qualified human review.
