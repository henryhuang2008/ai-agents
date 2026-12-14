# Run and Verify the Project

The project runs through `run_project.py`. The same underlying Python functions support data preparation and controlled benchmarks. See [staged reasoning](staged-reasoning.md) for the prompt files and stage outputs.

## Run as a Python script

Open `run_project.py` in your IDE, select the Python environment where this project is installed, and click **Run Python File**. The script finds the project directory from its own location and reads settings and credentials from `.env`.

Edit these settings near the top:

```python
TICKER = "MSFT"
QUESTION = "What was Microsoft's net cash from operating activities in fiscal year 2025?"
```

The script calls `execute_staged()` and reads all four files in `prompts/staged/`: evidence selection, calculation planning, verification, and the final answer. Edit those Markdown files to change the instructions. The calculation stage derives numeric output names from the question and references source facts; Python executes the arithmetic before verification.

The console prints the answer, citations, saved JSON path, and `Report with prompts:` followed by the Markdown report path. Open that `.md` file in your IDE and use **Open Preview** to inspect each stage's prompts, evidence, responses, calculations, and checks. Each successful execution normally makes four paid model requests; validation failures can stop it earlier. Answers depend on the evidence in the selected company's saved packet.

You can also call the script from Python:

```python
from run_project import ask, report_from_file

result = ask("What was Microsoft's operating cash flow in 2025?", ticker="MSFT")
print(result["answer"])
print(result["report_path"])

# This renders an existing saved answer without another API request.
# report_from_file("results/answers/your-answer-file.json")
```

Custom questions use the current code and evidence, with inferred numeric output names and no benchmark reference score. They do not require a benchmark freeze. Existing checklist-style answer records can still be rendered with `report_from_file()`.

## Set up Python when needed

Python 3.12 or newer is required. Use uv to synchronize the project environment. For a fresh checkout, run from the project root:

```powershell
uv sync --extra dev
```

Select .venv/Scripts/python.exe in your IDE. From PowerShell:

```powershell
uv run python run_project.py
```

Keep keys in `.env`; use `.env.example` as a template only when `.env` does not already exist. See [configuration](../config/README.md).

## Check settings and run offline tests

This Python code validates settings without contacting the model or displaying the API key:

```python
from pathlib import Path
from cot_research.config import load_settings

print(load_settings(Path.cwd()).public())
```

Run the tests from the project root:

```powershell
uv run --extra dev pytest -q
```

The tests use temporary artifacts and mocked provider responses. They make no paid model requests. An optional live connection check is available as `cot_research.llm.smoke.smoke(root)`; it makes paid requests within the shared budget.

## Prepare data when needed

If `data/` is missing or this is a fresh checkout, open `prepare_data.py` in your IDE and click **Run Python File**. It rebuilds all companies in the selected profile. You can also run it from PowerShell:

```powershell
uv run python prepare_data.py
```

This downloads or reads cached official SEC sources, extracts cash-flow data, and builds evidence packets plus reference questions. It recreates `data/raw/`, `data/processed/`, and `data/benchmark/` as needed. It requires SEC network access when the cache is missing and makes no model requests. After it finishes, run `run_project.py` to ask your question.

Offline tests create their own temporary data and can run without this preparation step. Keep `.env`, `config/`, `prompts/`, and the existing `results/budget.json` when rebuilding data; downloading the sources does not reset the model budget.

## Optional controlled benchmarks

The benchmark functions remain available directly from Python:

```python
from pathlib import Path
from cot_research.experiments.freeze import freeze
from cot_research.experiments.runner import run
from cot_research.experiments.report import report

root = Path.cwd()
freeze(root)
run(root, split="development", limit=1, question_id="MSFT-extraction")
report(root)
```

`run()` makes paid requests. `freeze()` records hashes and the installed environment; `report()` summarizes saved runs without model calls. Use `EXPERIMENT_CONFIG` in `.env` or the process environment to select a profile. Changed code, prompts, or data require a new experiment revision and a compatible recorded environment; historical freezes cannot be reused after such changes.

Benchmark reports are saved under `results/<experiment_id>/` as `report.md`, `summary.json`, CSV scores, and staged traces. Historical reports and source snapshots remain available, including the [completed DeepSeek report](../results/pilot-2025-v1/report.md).

## Budget and reproducibility

The shared authorization is US$1 total across providers, including previous DeepSeek work. `results/budget.json` tracks cumulative conservative costs and retained reservations. Switching providers does not reset the allowance. Estimates are not reconciled provider bills.

If a process is interrupted, inspect it before removing a stale `results/.runner.lock`. Keep historical results and source snapshots when changing the design.

For source-code navigation, read [architecture](architecture.md).
