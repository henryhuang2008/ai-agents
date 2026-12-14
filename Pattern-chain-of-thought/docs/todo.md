# CoT Research Implementation Checklist

Reference: [Research plan](research-plan.md)  
Status: Stages 2–8 baseline implemented and 600 planned runs recorded; expert review deferred  
Updated: 2026-12-12

Work through the phases in order and mark tasks complete as you go. The Python question script and experiment pipeline are implemented; paid requests use a persistent shared budget ledger. Reference checks are automated and financial interpretation remains provisional.

## Project choices

- Application: financial due diligence using SEC filings.
- Interface: Python script and local reports; no frontend.
- LLM gateway: DeepSeek by default, with optional OpenAI support.
- Initial experiment: fixed evidence packets, plain Python orchestration.
- Later extension: dynamic RAG, with LangGraph for retrieval and verification loops if needed. LangChain components are optional.

Initial execution: 600/600 attempts recorded, 596 valid responses, 4 validation failures retained. Conservative cumulative API-cost estimate: US$0.2316363 of US$1 authorized (not provider-reconciled billing). See [results](../results/pilot-2025-v1/report.md) and [analysis notes](analysis-notes.md).

## Project navigation

- [Getting started](getting-started.md): script usage and verification.
- [Code map](architecture.md): package responsibilities and reading order.
- [Configuration](../config/README.md): provider keys and experiment profiles.
- [x] Group source and tests by datasets, model access, and experiments.
- [x] Use `run_project.py` as the entry point and remove the unused CLI wrappers.
- [x] Include nested packages in experiment freeze hashes.
- [x] Extract snapshot creation/verification into `experiments/freeze.py`; keep execution in `runner.py`.
- [x] Extract the live check into `llm/smoke.py`; share gateway creation and the operation lock with the runner.
- [x] Add visible evidence, calculation, verification, and answer prompts in `prompts/staged/`.
- [x] Implement source-referenced Python calculation plans, verification gates, stage checkpoints, and readable traces.
- [x] Separate condition S and its profile/results from the original A-D experiments.
- [x] Rename the staged modules by responsibility: `plan_executor`, `prompt_loader`, `trace_writer`, and `workflow`.

## Already completed

- [x] Write the research plan in `docs/research-plan.md`.
- [x] Create `.env` with DeepSeek defaults and optional OpenAI settings.
- [x] Create `.env.example` without credentials.
- [x] Add `.gitignore` rules for local credentials, Python artifacts, and generated outputs.

## 1. Prepare configuration and research choices

- [x] Read the research plan and record choices in [research-choices.md](research-choices.md).
- [x] Enter `DEEPSEEK_API_KEY` in the local `.env` file; presence checked without displaying the key.
- [x] Check official model/tool documentation and select `deepseek-flash` with native thinking disabled consistently across conditions.
- [x] Verify authentication through DeepSeek's read-only model-list endpoint; `deepseek-flash` is listed.
- [x] Verify a generation/tool-calling round trip after paid authorization; DeepSeek calculator smoke test passed.
- [x] Defer optional OpenAI configuration. Keep `LLM_PROVIDER=deepseek` for the initial experiment.
- [x] Record the latest user authorization: US$1 total for paid tests and experiments, enforced cumulatively.
- [x] Choose the fiscal-year window, filing cutoff, company criteria, and provisional company split.
- [x] Start with numerical and citation evaluation; keep interpretations provisional, per user instruction.

Choices, credential setup, authentication, and a paid tool-call smoke test are complete. The current cumulative spending authorization is US$1. Never copy API keys into notes or reports.

## 2. Scaffold the Python project

- [x] Choose Python 3.12+ in `pyproject.toml`; initial environment is Python 3.12.10.
- [x] Create `.venv` and use its interpreter explicitly; shell activation is optional.
- [x] Create `pyproject.toml` with package metadata and runtime/development dependencies.
- [x] Install HTTPX, pandas, Pydantic, python-dotenv, the OpenAI SDK, and Beautiful Soup; use standard-library `decimal`.
- [x] Install `pytest` and implement financial, configuration, budget, source, and freeze checks.
- [x] Create `src/cot_research/`, `tests/`, and planned data/output directories.
- [x] Add `__init__.py` and configure package discovery.
- [x] Verify script imports, staged execution, report generation, and dependency compatibility.
- [x] Document installation and Python-script usage in the README.

Done when: a fresh environment can install the package and import the question script without making an API call.

## 3. Implement configuration and the LLM gateway

- [x] Load `.env` without overriding existing environment variables.
- [x] Validate provider and selected-provider configuration.
- [x] Implement a shared gateway interface with separate DeepSeek/OpenAI adapters.
- [x] Normalize final text, tool calls, usage, model metadata, and safe errors.
- [x] Handle DeepSeek native-thinking parameters separately from OpenAI.
- [x] Implement timeouts, bounded retries, and safe HTTP/connection errors.
- [x] Prevent credential logging and silent provider switching.
- [x] Verify both adapters and failure/budget handling using mocked responses.
- [x] Pass a paid DeepSeek calculator round trip with usage recorded in the global ledger.
- [ ] If OpenAI is configured, run a separate small compatibility check. Do not mix its results into the DeepSeek experiment.

DeepSeek live verification passed. OpenAI live verification is optional and deferred; its adapter passed mocked tests. There is no automatic fallback.

## 4. Build one verified financial case

- [x] Select one nonfinancial development company and one annual filing with comparable prior-period figures.
- [x] Check current SEC access guidance and configure an identifying user agent.
- [x] Implement cached downloads, bounded request rates, and retry backoff in `datasets/download.py`.
- [x] Save raw filing HTML, relevant XBRL data, accession number, source URL, filing date, and content hashes.
- [x] Implement extraction of net income, operating cash flow, reconciliation lines, and relevant notes in `datasets/extract.py`.
- [x] Preserve currency, units, signs, fiscal periods, and stable evidence IDs.
- [x] Handle missing facts explicitly; do not treat them as zero.
- [x] Cross-check original iXBRL totals against exact-accession SEC facts; validate displayed signs and bridge residuals. Qualified human review remains unavailable.
- [x] Build a fixed evidence packet that fits the model context window.
- [x] Write five questions covering extraction, reconciliation, attribution, interpretation, and evidence sufficiency.
- [x] Create automatically source-checked numerical references, calculations, citations, and tolerances; interpretive references remain provisional.

Saved source locators and reference calculations support manual reproduction. Automated checks passed for all 10 cases; expert review is not claimed.

## 5. Implement the four experimental conditions

- [x] Define Pydantic schemas for questions, evidence, financial facts, answers, tool calls, and run metadata.
- [x] Implement deterministic cash-flow reconciliation and driver-attribution functions in `experiments/calculations.py`.
- [x] Expose bounded calculation tools; do not execute arbitrary model-generated Python on the host.
- [x] Check calculation signs, source precision, rounding, missing values, and subtotal double-counting.
- [x] Implement condition A: direct answer, no checklist, no tools.
- [x] Implement condition B: investigation checklist, no tools.
- [x] Implement condition C: direct answer with calculation tools.
- [x] Implement condition D: investigation checklist with the same calculation tools.
- [x] Give every condition identical questions, evidence packets, and final-answer schemas.
- [x] Keep the checklist out of baseline instructions and schemas.
- [x] Request concise findings, citations, and reproducible calculations rather than private internal reasoning.
- [x] Implement bounded tool loops and explicit stopping conditions in `experiments/runner.py`.
- [x] Save prompts, answers, tool calls, errors, tokens, latency, configuration, and estimated cost under unique run IDs.
- [x] Add resumable execution that distinguishes completed runs from failed or incomplete attempts.
- [x] Run all four conditions on the development case and inspect the saved outputs.

Done when: the four conditions differ only in the intended checklist/tool settings, and each run has an auditable manifest.

## 6. Build the pilot benchmark and evaluation

- [x] Select the full 10-company cohort using the recorded selection criteria.
- [x] Assign companies to development (2), validation (2), and held-out test (6).
- [x] Build five questions per company: 50 total.
- [x] Verify all reference records before inspecting held-out model answers.
- [x] Keep all questions from each company in the same split.
- [x] Implement numerical pass/fail checks using source-derived tolerances, correct periods, and correct units.
- [x] Implement reconciliation residual and driver-contribution scoring.
- [x] Implement citation-ID checks and document the 0-3 interpretation rubric. Independent semantic support and expert interpretation scoring remain pending.
- [x] Record reference-review status and flag provisional interpretive labels.
- [x] Track invalid answers and API failures separately; unsupported-claim review remains deferred.
- [x] Verify evaluation on deliberately correct and incorrect financial examples.

Done when: benchmark records are versioned and scoring has been checked against known examples.

## 7. Validate, freeze, and run

- [x] Use only development and validation companies to refine prompts, tools, and scoring.
- [x] Set resource limits, retry limits, repetitions, and randomized condition ordering.
- [x] Estimate the full run cost using actual development usage and current provider prices.
- [x] Add a spending guard that accounts for additional tool requests and retries. Record when provider usage data is unavailable.
- [x] Freeze company splits, evidence hashes, references, prompts, model settings, and scoring rules.
- [x] Record all 600 attempts: 120 development, 120 validation, and 360 held-out test runs. Keep the four invalid test outputs as failures; do not rerun selectively.
- [x] Record extra development iterations and retries separately; they add cost beyond the planned matrix.
- [x] Do not change prompts or tune against held-out results during the test run.
- [x] Record incomplete runs and failures explicitly rather than silently dropping them.

Done when: all planned runs are accounted for and the held-out evaluation matches the frozen configuration.

## 8. Analyze and report

- [x] Compare D versus C on numerical-task pass rate; report B versus A as a supporting comparison.
- [x] Report results by task family, company, and repetition.
- [x] Summarize structural citation checks, completion, latency, and cost. Interpretive, abstention, and semantic-support judgments remain provisional.
- [x] Account for company clustering when reporting uncertainty; acknowledge the small held-out sample.
- [x] Include representative correct answers, failures, and unresolved cases.
- [x] Document extraction limitations, historical-data memorization risk, and reviewer availability.
- [x] Produce a local Markdown report and machine-readable result tables.
- [x] Record the observed numerical comparison and its limits; do not claim validated interpretive improvement.

Completed baseline: report, CSV tables, source/code/environment freeze, per-run manifests, and final integrity audit are saved. Independent semantic citation and expert financial review remain deferred, as agreed.

## Suggested first manual session

1. Read `docs/analysis-notes.md` and `results/pilot-2025-v1/report.md`.
2. Inspect the four retained operational failures and representative numerical errors.
3. Call `cot_research.experiments.report.report(root)` to regenerate benchmark tables locally; it makes no model calls.
4. Plan any follow-up as a new experiment while retaining the cumulative budget ledger.

No frontend is needed for any phase in this checklist.

## Provider cleanup

Authorized scope: [PLAN.md](PLAN.md).

- [x] Remove the discontinued provider's settings, request branches, profiles, credentials, dedicated tests, and generated outputs.
- [x] Preserve other providers' data and credentials and the cumulative spending ledger.
- [x] Select the DeepSeek staged profile and retain direct-script execution.
- [x] Verify tests, scoped quality checks, configuration, and retired-provider reference removal.

Validation: 76 offline tests passed; lint and type checks passed for modified source files. Local settings select DeepSeek and match the staged profile. No retired-provider references remain in project-owned files. No API calls were made during cleanup.

## CoT terminology clarification

- [x] Explain the distinction between the sequential workflow and the calculation stage's structured, text-based CoT-style prompting in the research plan and staged workflow guide.
- [x] Verify the description against the calculation prompt, schemas, and workflow; retain the existing model settings and implementation.
