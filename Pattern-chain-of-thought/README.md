# CoT Research

A Python project for auditable financial analysis using public SEC filings. The question script selects evidence, plans calculations, executes them in Python, verifies the results, and writes a cited answer. DeepSeek is the default provider; OpenAI is also supported.

**Read the AI prompts:** [Evidence](prompts/staged/01-evidence.md) → [Calculation](prompts/staged/02-calculate.md) → [Verification](prompts/staged/03-verify.md) → [Answer](prompts/staged/04-answer.md).

## Run the project

Open [`run_project.py`](run_project.py), select the project's Python environment in your IDE, and edit:

```python
TICKER = "MSFT"
QUESTION = "What was Microsoft's net cash from operating activities in fiscal year 2025?"
```

Click **Run Python File**. The script loads credentials and the selected profile from `.env`, runs the four staged prompts, and prints the answer. It saves a JSON record and a readable Markdown report under `results/answers/`. The report includes every stage's prompts, evidence, AI response, Python calculations, and verification checks.

If `data/` is missing, run [`prepare_data.py`](prepare_data.py) first to download the SEC sources and rebuild the evidence packets. This preparation makes no model requests.

You can also use the script from Python:

```python
from run_project import ask, report_from_file

result = ask("What was Microsoft's operating cash flow in 2025?", ticker="MSFT")
print(result["answer"])
print(result["report_path"])

# Render an existing answer without another model request:
# report_from_file("results/answers/your-answer-file.json")
```

Model requests use the shared US$1 cumulative allowance, including previous DeepSeek work. Keep `results/budget.json`; cost figures are conservative estimates rather than provider-reconciled bills.

## Find the code

```text
run_project.py                         Run a question, save its answer and report
prepare_data.py                        Rebuild SEC sources and evidence packets
prompts/staged/*.md                     Four editable AI prompt templates
src/cot_research/
  config.py, models.py, storage.py      Settings, validated records, and file operations
  experiments/staged/workflow.py       Execute the four reasoning stages
  experiments/staged/plan_executor.py  Resolve source facts and run arithmetic
  experiments/question_report.py       Render prompts and results as Markdown
  llm/                                 Provider requests and shared budget
  datasets/                            Prepare SEC data and evidence packets
```

Start with `run_project.py`, then `experiments/staged/workflow.py`. Data preparation and controlled benchmark runs remain available as Python library functions. See the [code map](docs/architecture.md) for their responsibilities.

## Setup and tests

See [getting started](docs/getting-started.md) for environment setup, settings, data preparation, and benchmark examples. In the prepared workspace, run offline tests with:

```powershell
uv run --extra dev pytest -q
```

Tests mock model responses and make no paid requests.

## Research artifacts

The first pilot used DeepSeek: 600 attempts, with 596 valid responses and four retained failures. Read the [findings and limitations](docs/analysis-notes.md) or its [report](results/pilot-2025-v1/report.md). Historical results and original source archives remain under `results/`.

Custom questions have no benchmark reference score. Numerical references in controlled experiments are automatically source-checked; financial interpretation and semantic citation support remain provisional. A successful example establishes integration, not an accuracy advantage.

More detail: [configuration](config/README.md), [staged workflow](docs/staged-reasoning.md), [research plan](docs/research-plan.md), [recorded choices](docs/research-choices.md), and [checklist](docs/todo.md).
