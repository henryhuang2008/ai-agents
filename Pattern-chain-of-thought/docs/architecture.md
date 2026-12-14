# Code Map

Start with `run_project.py`, which calls the four-stage workflow directly. The implementation is grouped into data preparation, model access, staged reasoning, and reports.

```text
run_project.py                 Question settings, ask(), output, and report saving
prepare_data.py                Rebuild source data and evidence packets
prompts/staged/                Four editable AI prompt files
src/cot_research/
  config.py                    Environment settings and experiment profiles
  models.py                    Validated questions, answers, and tool arguments
  storage.py                   JSON files, timestamps, and content hashes

  datasets/
    download.py                Download/cache SEC filings and metadata
    extract.py                 Extract source-checked cash-flow cases
    benchmark.py               Build evidence packets and reference questions

  llm/
    gateway.py                 Provider requests and gateway construction
    budget.py                  Shared spending ledger and operation lock
    smoke.py                   Optional live provider/calculator check

  experiments/
    calculations.py            Bounded decimal arithmetic
    question_report.py         Custom-question Markdown reports, including prompts
    staged/
      workflow.py              Run the four reasoning stages
      prompt_loader.py         Read Markdown prompts and build model messages
      plan_executor.py         Resolve source references and execute arithmetic
      models.py                Stage-output schemas
      trace_writer.py          Benchmark audit traces

    prompts.py                 Older A-D baseline prompt conditions
    runner.py                  Optional controlled benchmark runner
    evaluate.py                Benchmark numerical reference checks
    freeze.py                  Immutable benchmark snapshots
    report.py                  Benchmark comparisons and CSV/Markdown reports
```

## Follow a question

```mermaid
flowchart LR
    Script[run_project.py: ask] --> Packet[Read company evidence packet]
    Packet --> Evidence[01: select evidence]
    Evidence --> Plan[02: plan calculations]
    Plan --> Python[Execute arithmetic in Python]
    Python --> Verify[03: verify]
    Verify --> Answer[04: answer]
    Answer --> Report[Save JSON and Markdown report]
```

`run_project.py` calls `execute_staged()` in `experiments/staged/workflow.py`. Each stage reads its Markdown template through `prompt_loader.py`, builds a system/user message pair, and calls the provider gateway. The calculation plan is executed by `plan_executor.py`. The staged workflow validates source references, arithmetic consistency, periods, units, and citations. Custom questions have no benchmark reference score.

Only the gateway makes model requests. Data preparation downloads SEC data or uses its cache; rendering an existing answer report uses local files.

## Where to make a change

| Change | Start here |
| --- | --- |
| Question, company, or script output | `run_project.py` |
| Provider, model, or budget | `.env`, `config.py`, and the selected profile |
| AI stage instructions | `prompts/staged/*.md` |
| Stage ordering or checks | `experiments/staged/workflow.py` |
| Stage output schemas | `experiments/staged/models.py` |
| Source references or calculation execution | `experiments/staged/plan_executor.py` |
| Custom-question report | `experiments/question_report.py` |
| Financial extraction | `datasets/extract.py` |
| Evidence packets and benchmark questions | `datasets/benchmark.py` |
| Optional benchmark execution and scoring | `experiments/runner.py` and `evaluate.py` |
| Optional benchmark reports and snapshots | `experiments/report.py` and `freeze.py` |

## Data and outputs

| Location | Purpose |
| --- | --- |
| `.env` | Local credentials and runtime settings; excluded from Git |
| `config/` | Provider/model settings, company cohort, and request limits |
| `data/raw/` | Original SEC sources and provenance |
| `data/processed/` | Extracted cases and source cross-checks |
| `data/benchmark/packets/` | Company evidence supplied to the AI |
| `results/answers/` | Custom-question JSON records and Markdown reports |
| `results/<experiment_id>/` | Controlled benchmark results and historical archives |
| `results/budget.json` | Shared spending ledger |

Tests cover data preparation, model adapters and budgets, staged execution, Python-script behavior, and report generation. They use temporary files and mocked providers.

The controlled benchmark modules remain as Python APIs for research comparisons. Historical source archives under `results/` preserve their original imports and interfaces. Refactoring current code changes its hashes; use a new revision for changed frozen experiments.
