# Project structure

This is the proposed layout for the implementation described in [PLAN.md](PLAN.md) and [todo.md](todo.md). Start with the taxi case. Add the subway and airline modules when their stages begin.

```text
Pattern-chain-of-thought/
├── AGENTS.md                           # Project scope and implementation rules
├── pyproject.toml                       # Package, dependencies, and CLI entry point
├── uv.lock                              # Resolved dependency versions
├── docs/
│   ├── PLAN.md
│   ├── todo.md
│   ├── PROJECT_STRUCTURE.md
│   └── REPRODUCE.md
├── mock_data/
│   ├── taxi/
│   │   ├── v1.json                      # The 100 mock trips used for evaluation
│   │   └── examples.json                # Separate worked examples for few-shot prompting
│   ├── subway/
│   │   └── v1.json                      # Mock timetable, transfers, and closure notice
│   └── airline/
│       └── v1.json                      # Mock flight counts and incident records
├── src/
│   └── cot_patterns/
│       ├── __init__.py
│       ├── cli.py                       # Build references, run methods, and generate reports
│       ├── models.py                    # Pydantic models for case, answer, and run records
│       ├── deepseek.py                  # ChatDeepSeek setup and environment configuration
│       ├── cases/                       # Fixture loading, case inputs, and local tools
│       │   ├── taxi.py
│       │   ├── subway.py
│       │   └── airline.py
│       │   ├── workflows/              # LangGraph state, helpers, and method graphs
│       │   │   ├── common/             # Shared state and graph helpers
│       │   │   │   ├── core.py
│       │   │   │   └── state.py
│       │   │   ├── methods/            # One builder per reasoning pattern
│       │   │   │   ├── prompting.py    # Direct answer, zero-shot, and few-shot
│       │   │   │   ├── decomposition.py
│       │   │   │   ├── program_aided.py
│       │   │   │   ├── self_consistency.py
│       │   │   │   ├── tree_of_thoughts.py
│       │   │   │   ├── react.py
│       │   │   │   └── verification.py
│       │   │   └── registry.py         # Matches method names to graph builders
│       ├── evaluation/                  # Deterministic references and case-specific scoring
│       │   ├── taxi.py
│       │   ├── subway.py
│       │   └── airline.py
│       └── reporting.py                 # Markdown comparisons from saved runs and scores
├── tests/                               # Focused fixture, reference, and configuration tests
└── generated_outputs/                   # Generated output
    ├── references/<case>/<fixture-version>.json
    ├── runs/<case>/<method>/<run-id>.json
    └── reports/<case>/<comparison-id>.md
```

## How the pieces fit

1. **Prepare the reference.** Load versioned input data, validate the case inputs, and calculate the expected answer in plain Python. Save the reference under `generated_outputs/references/`.
2. **Run a method.** The CLI loads the fixture and selects a workflow. LangGraph coordinates calls to `ChatDeepSeek` and any allowed local tools. Workflow inputs come from the fixture and the method’s prompt or worked example. Save the answer, model configuration, fixture version, relevant intermediate outputs, and usage in a JSON run record.
3. **Score and report.** The evaluator combines the saved run with the matching reference. The report compares answers and shows the evidence, costs in model calls and tokens, and failures or abstentions. Reference generation and reporting run locally.

## Proposed CLI

```text
uv run cot-patterns build-reference --case taxi --fixture v1
uv run cot-patterns run --case taxi --fixture v1 --method direct
uv run cot-patterns report --case taxi --fixture v1 --run-id <run-id>
```

Pass `--run-id` once per run to compare several methods in one report.

## Local DeepSeek configuration

The user will add `DEEPSEEK_API_KEY` later, either to their environment or to a local `.env` file at the project root. Use `DEEPSEEK_MODEL` to select the model. Process environment variables take precedence over `.env` values.

The `run` command needs the key before calling DeepSeek. `build-reference` and `report` work with local files and can run without it. Keep the key in the local environment and save only nonsecret model settings in run records.
