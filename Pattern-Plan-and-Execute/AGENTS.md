# Project instructions

This project is the plain Python Plan-and-Execute research brief agent. Use the parent instructions together with the project-specific architecture in `docs/plan.md` and implementation/verification status in `docs/todo.md`. The user's instruction to implement all checklist stages on 2026-12-12 approved that redesign.

## Working conventions

- Use uv for dependencies and Python commands; start the application with `uv run python main.py`.
- Keep script startup import-safe. Add no argparse, Typer, Click, or installed CLI entry point.
- Use the official OpenAI SDK in the local gateway. DeepSeek is the default; OpenAI is the optional alternative.
- Preserve `.env`; update `.env.example` for configuration changes. Never expose credentials in logs, prompts, reports, or tests.
- Keep orchestration in the plain Python runner. Task objectives and dependencies come from plans; no framework or fixed research sequence is required.
- Keep scripted offline evidence separate from live model/source observations. Check TODO items only when their implementation and relevant checks are complete.
- Run pytest, Ruff lint/format checks, and mypy after substantive logic changes. Keep planning, README, and `docs/STRUCTURE.md` synchronized with the actual implementation.

## Project structure

```text
.
|-- AGENTS.md
|-- main.py
|-- pyproject.toml
|-- uv.lock
|-- .env.example
|-- README.md
|-- docs/                          # Plan, checklist, structure, acceptance, evaluation/history
|-- src/plan_and_execute/
|   |-- config.py
|   |-- models.py
|   |-- reporting.py
|   |-- agent/
|   |   |-- runner.py              # Orchestration entry point
|   |   |-- prompts.py             # Shared role instructions
|   |   |-- roles/                 # Planner, executor, reviewer, replanner, writer
|   |   `-- runtime/               # Budget and run state
|   |-- llm/                       # SDK gateway and role bindings
|   |-- tools/                     # Discovery, retrieval, evidence, validated dispatch
|   `-- data/research/corpus.json
|-- tests/                         # Offline contracts, source tools, gateway, runner, startup
|-- scripts/                       # Direct Python offline/live evaluation scripts
`-- outputs/                       # Ignored generated briefs and audit records
```

The shared parent `AGENTS.md` remains generic for other projects; this file records this project's current structure.
