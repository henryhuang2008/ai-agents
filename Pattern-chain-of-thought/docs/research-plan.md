# Chain-of-Thought Research: Financial Due Diligence

Status: Baseline implemented; 600-run initial experiment recorded  
Date: 2026-12-12  
Current scope: Python question script, source-data pipeline, provider gateway, controlled experiments, and numerical reporting. No frontend.

Provider setup: DeepSeek is the default, using config/deepseek-staged.json for the four-stage workflow. OpenAI is optional. The original DeepSeek baseline and shared cumulative spending ledger are preserved.

Initial choices and readiness: [research-choices.md](research-choices.md). Latest API spending authorization is US$1 cumulatively, including paid smoke tests and experiments. Numerical and citation-ID evaluation come first; interpretations and semantic citation support remain provisional.

## 1. Objective

Build a Python research framework to test whether an explicit investigation checklist improves an AI model's financial analysis, and whether that improvement persists when the model can use calculation tools.

The practical task is to explain differences between a company's reported earnings and operating cash flow using public filings, reproducible calculations, and cited evidence.

Primary research question:

> Does structured investigation improve financial-analysis accuracy beyond the benefit of access to calculation tools?

This study evaluates observable answers, evidence, and tool use. It does not claim to reveal the model's internal reasoning. Longer explanations are not a measure of success.

### What Chain-of-Thought means in this project

The current staged implementation uses **structured, text-based CoT-style prompting in the calculation stage**. The AI writes an explicit intermediate calculation plan as JSON before the final answer. Python resolves the plan's source references and executes the arithmetic. This is a public task artifact, not a transcript of the model's private internal reasoning.

The complete four-stage pipeline is a sequential LLM workflow:

| Stage | AI output | Application behavior |
| --- | --- | --- |
| Evidence selection | Relevant source row IDs and limitations | Validate references and collect source facts |
| Calculation planning | Ordered operations, source references, and concise notes | Validate the plan and execute arithmetic in Python |
| Verification | Checks, evidence references, and a verdict | Stop on failed checks or continue with disclosed limitations |
| Final answer | Numbers, citations, explanation, and limitations | Check consistency with executed calculations and source metadata |

Running these stages one after another does not, by itself, make the pipeline Chain-of-Thought. The CoT-style element is the explicit intermediate calculation plan. It uses structured JSON text rather than an unrestricted "think step by step" explanation. Some questions need no calculations; their calculation stage may legitimately return an empty plan.

For example, to compare operating cash flow with net income, the AI identifies the relevant source facts and plans a subtraction using their exact IDs. Python computes the difference, the verification stage checks it, and the final-answer stage uses the computed value. Allowed operations are `sum`, `subtract`, and `max_abs`; operands must reference supplied source facts or earlier calculation keys. The application does not execute arbitrary AI-generated code.

The accurate project description is **a multi-stage AI workflow with structured reasoning plans and Python calculation tools**. This terminology does not require a dedicated reasoning model or a change to native thinking settings. It also does not demonstrate an accuracy improvement: the completed A-D checklist/tool baseline and the staged S method must remain separate in analysis.

Read the [calculation prompt](../prompts/staged/02-calculate.md), [stage orchestration](../src/cot_research/experiments/staged/workflow.py), and [plan executor](../src/cot_research/experiments/staged/plan_executor.py). The [staged workflow guide](staged-reasoning.md) explains how to inspect saved prompts, plans, Python results, and checks.

## 2. Representative task

Example question, to be populated with actual filing data:

> Net income increased while operating cash flow declined. Which reported items explain the divergence? Does the available evidence support a temporary timing explanation, a recurring operating issue, or an unresolved conclusion?

A successful response should:

1. Identify the correct company, filing, reporting periods, currency, and units.
2. Reconcile net income to operating cash flow for both periods.
3. Calculate which changes contribute most to the divergence.
4. Cite relevant statements and footnotes.
5. Distinguish reported facts from interpretations and management claims.
6. State what cannot be determined from the supplied evidence.

For each period, the numerical bridge is:

`Operating cash flow = net income + noncash adjustments + other reported operating adjustments`

The change in each signed adjustment explains its contribution to the change in the cash-flow-versus-income gap. Use the issuer's reported classification and avoid counting both component lines and their subtotal.

## 3. Pilot scope

Use 10 US-listed, nonfinancial companies and five questions per company: 50 questions total. This is an exploratory pilot; a larger study would be needed to establish general results.

Select companies using documented criteria before running model experiments. Include a mix of industries and financial conditions, rather than selecting only examples known to produce striking results. The target phenomenon must be checked from actual filings; not every selected company needs to exhibit it.

For each company, collect one target annual filing and any earlier filing needed to resolve a restatement or comparison. Prefer a completed fiscal year with comparable prior-period figures. Record the exact accession numbers and a fixed evidence cutoff.

Question families:

| Family | Example | Principal check |
| --- | --- | --- |
| Financial extraction | What are net income and operating cash flow in each period? | Correct values, periods, and units |
| Cash-flow reconciliation | How does net income reconcile to operating cash flow? | Arithmetic and completeness |
| Driver attribution | Which changes explain the cash-flow divergence? | Signed contributions and ranking |
| Evidence interpretation | Do the notes support a timing explanation? | Citation support and calibrated claims |
| Evidence sufficiency | What additional evidence would distinguish the explanations? | Appropriate uncertainty |

Exclude banks and insurers initially because their statements need different analysis conventions. Defer scanned PDFs, quarterly year-to-date transformations, forecasting, and investment recommendations.

## 4. Data and provenance

Use SEC EDGAR filings as the primary source:

- [EDGAR APIs and developer resources](https://www.sec.gov/search-filings/edgar-application-programming-interfaces)
- [SEC automated-access guidance](https://www.sec.gov/about/developer-resources)

Store the raw filing HTML, relevant XBRL facts, and extracted passages. Preserve source URLs, accession numbers, filing dates, fiscal periods, units, extraction versions, and content hashes.

Use XBRL to assist extraction, then reconcile against the actual statement and notes. Company-specific tags, dimensional facts, differing period contexts, and restatements require explicit handling. An absent standardized tag must not silently become a zero.

Before downloading, verify the SEC's current access requirements. Use an identifying user agent, caching, bounded request rates, and retry backoff. Do not include unnecessary personal information in logs.

Treat filing content as evidence rather than executable instructions. Keep credentials outside datasets and source control.

## 5. Experimental design

Run a 2-by-2 comparison:

| Condition | Investigation checklist | Python calculation tools |
| --- | --- | --- |
| A: Direct baseline | No | No |
| B: Structured investigation | Yes | No |
| C: Tool-assisted baseline | No | Yes |
| D: Structured investigation with tools | Yes | Yes |

All four conditions receive the same question and the same frozen evidence packet. Use packets that fit within the selected model's context window. This first experiment tests structure and calculation access without introducing retrieval quality as another variable. Hold native model thinking mode fixed across conditions; the initial DeepSeek configuration disables it so that checklist instructions are the reasoning treatment.

The checklist asks the model to verify periods and units, reconcile values, assess competing explanations, and check citations. Request concise final findings and auditable calculations; do not require disclosure of private internal reasoning.

Use the same final-answer schema across conditions: answer, financial facts, calculations, cited evidence, interpretation, and limitations. The baseline schema must not contain the treatment checklist.

For tool-enabled conditions, expose bounded, read-only financial calculation functions through Python. Log inputs and outputs. Do not execute arbitrary model-generated code on the host. Use identical tool definitions and limits in C and D.

Control and record:

- Model identifier or snapshot, API settings, and prompt versions.
- Evidence packet version and question version.
- Maximum output tokens, context size, tool-call limit, and stopping rules.
- Token usage, tool calls, retries, elapsed time, and actual API cost.
- Randomized condition execution order to reduce time-related bias.

Set comparable resource limits where possible. Since tools consume additional resources, report both quality and cost rather than treating every run as equally expensive. A later experiment can compare conditions at matched budgets.

Run three repetitions per question and condition to estimate variability: 600 planned model runs across development, validation, and test sets. Report each split separately. Repetitions do not create independent financial cases.

## 6. Reference answers and data splits

Create a reference record for every question before inspecting held-out model answers:

- Verified numerical values with units, periods, and source locators.
- Expected reconciliation and contribution calculations.
- Evidence supporting or weakening each permitted interpretation.
- Acceptable alternative answers and required uncertainty.
- Question-specific scoring notes.

Calculate numerical references deterministically in Python and manually check them against the filing. Interpretive answers require a human reviewer with financial-statement knowledge; a second reviewer should adjudicate ambiguous cases when available. Record review status. If review is unavailable, limit claims to verified numerical and citation checks and label interpretive scores provisional.

Split by company to keep related questions together:

| Split | Companies | Questions | Use |
| --- | --- | --- | --- |
| Development | 2 | 10 | Build extraction and prompts |
| Validation | 2 | 10 | Choose configuration and scoring thresholds |
| Held-out test | 6 | 30 | Evaluate the frozen experiment |

Freeze company assignments, prompts, packets, references, and scoring rules before the test run. Do not tune using held-out failures. Historical public filings may already be present in model training data; this pilot cannot eliminate memorization risk. Record model and filing dates, and consider a prospective or controlled numerical benchmark in a follow-up study.

## 7. Evaluation

Primary outcome: paired difference in numerical-task pass rate between D and C on held-out questions, with B versus A as a supporting comparison. Define numerical pass as all required values and calculations meeting the recorded question-specific tolerance, with correct periods and units. Apply this outcome only to questions with predefined numerical targets and report denominators explicitly. Interpretation-only questions are not numerical failures. Initial interpretive findings remain provisional and are excluded from headline effectiveness claims until qualified review is available.

Use tolerances derived from the source's reporting precision. Record handling of rounding and materiality in each reference; do not choose tolerances after seeing model errors.

Secondary outcomes:

| Metric | Evaluation method |
| --- | --- |
| Reconciliation residual | Deterministic comparison with the verified statement bridge |
| Driver attribution | Correct contribution amounts, signs, and ordering |
| Citation support | Check that cited passages exist and support the linked claim |
| Interpretation quality | Blind human scoring against a fixed rubric |
| Unsupported claims | Count material claims without supporting evidence |
| Appropriate abstention | Check whether insufficient evidence is acknowledged |
| Operational performance | Completion rate, latency, tokens, tool calls, and cost |

Score interpretation on a predefined 0-3 scale: unsupported or wrong; partly supported with material omissions; mostly supported with minor omissions; fully supported with appropriate uncertainty. Hide condition labels from reviewers where practical.

Report per-question paired outcomes, company-level summaries, variation across repetitions, and uncertainty intervals that account for company clustering. With only six held-out companies, treat intervals as descriptive and avoid strong significance claims. Report the structure effect with and without tools and their interaction as exploratory results.

Do not use an LLM judge as the sole authority. If used for triage, compare a sample of its judgments with human scoring.

After the main evaluation, run a separately reported robustness set using reordered evidence, irrelevant passages, or omitted evidence. Reordering should preserve answers; removal of decisive evidence should increase uncertainty. Do not silently add these runs to the original 600-run budget.

## 8. Proposed Python implementation

Recommended initial stack:

- `httpx`: SEC downloads and retries.
- `pandas` and standard-library `decimal`: tabular processing and reproducible arithmetic.
- `beautifulsoup4` or `lxml`: filing HTML extraction.
- `pydantic`: question, evidence, tool, and answer schemas.
- A shared Python LLM gateway interface supporting DeepSeek and OpenAI, with DeepSeek selected by default. Use provider adapters and the OpenAI Python SDK where the required API features are compatible; account for provider differences in tool calls and response formats.
- `python-dotenv`: load local configuration from `.env` without overriding explicitly supplied environment variables.
- `pytest`: financial reconciliation, unit handling, and dataset-integrity checks.

Keep framework dependencies minimal until the experiment works. Use `run_project.py` and local report files, with Python library functions for controlled benchmarks. No frontend or dashboard is in scope.

Local model configuration:

- `.env` holds local configuration and credentials and is excluded from Git.
- `.env.example` documents the same variable names with blank credentials.
- `LLM_PROVIDER=deepseek` selects DeepSeek by default; `openai` selects OpenAI explicitly.
- `DEEPSEEK_API_KEY`, `DEEPSEEK_BASE_URL`, and `DEEPSEEK_MODEL` configure DeepSeek. The endpoint is `https://api.deepseek.com` and the model identifier is `deepseek-flash`. On 2026-12-06, the configured key authenticated successfully to the read-only model-list endpoint and that model was listed. Generation quota and live tool calling remain unverified; no generation requests were made.
- `DEEPSEEK_THINKING=disabled` records the fixed native-thinking choice for the initial experiment. The future adapter must translate it to the provider's supported API parameter.
- `OPENAI_API_KEY`, `OPENAI_BASE_URL`, and `OPENAI_MODEL` configure OpenAI. The endpoint defaults to `https://api.openai.com/v1`; choose an OpenAI model before enabling that provider.
- The configured `.env` uses `LLM_PAID_CALLS_ENABLED=true` and `LLM_BUDGET_USD=1` under the latest user authorization. The runner enforces the lower of the environment budget and recorded experiment authorization with a persistent reservation ledger; `.env.example` defaults to disabled calls and zero budget.

Here, LLM gateway means the project's shared Python provider interface, rather than an assumed third-party gateway service. The implemented runner validates selected-provider configuration, keeps secrets out of saved output, and never silently switches providers. DeepSeek has passed a live tool-call smoke test; OpenAI is tested with mocked responses only. Keep provider and model fixed within a controlled experiment; report any cross-provider comparison separately.

Current layout (see [code map](architecture.md) for details):

```text
docs/
  research-plan.md
data/
  raw/                  # Cached source filings; excluded from Git as appropriate
  processed/            # Normalized facts and evidence packets
  benchmark/            # Questions, references, and split manifests
run_project.py          # Ask a question through the four staged prompts
src/cot_research/
  config.py             # Environment and experiment profile selection
  models.py             # Validated input/output records
  storage.py            # Atomic files and hashes
  datasets/             # SEC download, extraction, and benchmark construction
  llm/                  # Provider gateway and shared budget accounting
  experiments/          # Prompts, calculations, runner, evaluation, reporting
tests/
results/                # Run manifests, scores, and reports
pyproject.toml
.env                    # Local credentials; excluded from Git
.env.example            # Variable names only; no credentials
.gitignore
```

Model outputs must link to stable evidence IDs and source locations. Every run should be reproducible from a manifest recording data hashes, configuration, prompts, and tool definitions. Exact API outputs may still vary.

## 9. Implementation stages and review gates

| Stage | Work | Completion evidence |
| --- | --- | --- |
| 1. Design | Confirm scope, model, cost ceiling, and review availability | Agreed experiment configuration |
| 2. Data prototype | Process one development company | Manually verified statement bridge and citations |
| 3. Benchmark | Build the 50 questions and company splits | Versioned references with review status |
| 4. Runner | Implement four conditions and bounded tools | Successful development runs with complete logs |
| 5. Validation | Check prompts, scoring, and resource usage | Frozen configuration and cost estimate |
| 6. Held-out evaluation | Run the test split without tuning | Complete results or explicitly recorded failures |
| 7. Analysis | Compare quality, uncertainty, and cost | Reproducible report with representative successes and failures |

Before the full run, estimate cost from development usage using current provider prices. The initial planned workload is 600 runs, but prompt iteration, retries, adjudication, and robustness checks add work. Set a monetary ceiling and stop before exceeding it; do not assume a fixed dollar cost at this planning stage.

## 10. Success criteria and risks

The project succeeds as research if it produces a reproducible benchmark and a credible comparison, including a null or negative result. It does not need to show that structured reasoning wins.

A positive finding requires a consistent observed improvement on the predefined outcomes, supported by cited evidence and acceptable cost. The pilot alone cannot establish general financial reasoning ability.

Main risks and responses:

- **Extraction errors:** Verify against original statements and retain source provenance.
- **Different accounting conventions:** Restrict the pilot and document issuer-specific treatments.
- **Subjective conclusions:** Use explicit rubrics, reviewer adjudication, and uncertainty labels.
- **Treatment contamination:** Keep evidence and answer schemas identical and isolate the checklist instruction.
- **Model knowledge leakage:** Disclose historical-data limitations and avoid claiming a clean training holdout.
- **Small sample:** Report company-level variability and reserve broad conclusions for an expanded study.
- **Tool or API failures:** Record failures separately from incorrect answers and use bounded retries.

## 11. Decisions for review

Proposed defaults:

- [x] Use financial due diligence as the initial application.
- [x] Implement the 10-company, 50-question pilot and four-condition design.
- [x] Support DeepSeek and OpenAI through a shared Python LLM gateway, with DeepSeek selected by default.
- [x] Use a Python question script and local reports, with no frontend.
- [x] Verify DeepSeek model capabilities with a live bounded calculator test; optional OpenAI selection remains deferred.
- [x] Record the latest US$1 cumulative authorization and enforce reservations across all paid requests.
- [x] Start with numerical and citation evaluation; interpretive results remain provisional.
- [x] Begin implementation and expand to the approved baseline pipeline.

Implementation and run status are tracked in [todo.md](todo.md); generated reports are under `results/pilot-2025-v1/`.
