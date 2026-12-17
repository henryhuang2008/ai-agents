# Project structure

Version 0.2.0 implements the research agent with ordinary Python. This tree lists application, test, and documentation files; environments, caches, built packages, and generated output directories are omitted from the detailed listing.

```text
.
|-- AGENTS.md
|-- main.py
|-- pyproject.toml
|-- uv.lock
|-- .python-version
|-- .env.example
|-- .gitignore
|-- README.md
|-- docs/
|   |-- plan.md
|   |-- todo.md
|   |-- STRUCTURE.md
|   |-- research-verification.md
|   |-- research-evaluation-offline.json
|   |-- research-evaluation-live.json
|   |-- research-evaluation-live-initial.json
|   |-- research-evaluation-live-recheck.json
|   |-- research-evaluation-live-before-catalog-fix.json
|   |-- examples/                  # Selected plans, revisions, brief, and manifest
|   |-- plan-v1.md
|   |-- todo-v1.md
|   `-- verification-results.json  # Historical support-agent results only
|-- src/plan_and_execute/
|   |-- __init__.py
|   |-- config.py
|   |-- models.py
|   |-- reporting.py
|   |-- agent/
|   |   |-- __init__.py
|   |   |-- runner.py               # Public orchestration entry point
|   |   |-- prompts.py              # Shared role instructions
|   |   |-- roles/                  # Plan-and-Execute responsibilities
|   |   |   |-- __init__.py
|   |   |   |-- planner.py
|   |   |   |-- executor.py
|   |   |   |-- reviewer.py
|   |   |   |-- replanner.py
|   |   |   `-- writer.py
|   |   `-- runtime/                # Shared execution infrastructure
|   |       |-- __init__.py
|   |       |-- budget.py
|   |       `-- state.py
|   |-- llm/
|   |   |-- __init__.py
|   |   |-- gateway.py
|   |   `-- roles.py
|   |-- tools/
|   |   |-- __init__.py
|   |   |-- search.py
|   |   |-- fetch.py
|   |   |-- evidence.py
|   |   `-- registry.py
|   `-- data/
|       |-- __init__.py
|       `-- research/corpus.json
|-- tests/
|   |-- conftest.py
|   |-- test_config.py
|   |-- test_models.py
|   |-- test_gateway.py
|   |-- test_tools.py
|   |-- test_runner.py
|   |-- test_main.py
|   `-- test_evaluation.py
`-- scripts/
    |-- evaluate.py
    `-- verify_live.py
```

`main.py` is the import-safe script entry point. `config.py` resolves environment settings and the provider/model for each role. `models.py` owns immutable validated plans, typed task actions, outputs, source records, evidence, and briefs. `reporting.py` displays progress and writes the audit manifest, events, and cited Markdown.

`agent/runner.py` manages one sequential run. `agent/roles/planner.py` decomposes the goal once, `agent/roles/executor.py` runs a bounded action loop for the current plan task, `agent/roles/reviewer.py` checks outputs against task criteria and the remaining plan, `agent/roles/replanner.py` validates meaningful plan changes, and `agent/roles/writer.py` renders accepted evidence with a deterministic partial fallback. `agent/runtime/state.py` retains plans, results, supersession, and history; `agent/runtime/budget.py` shares execution limits and a finalization reserve across all components.

`run_research()` selects ready tasks and checks the budget. Its helpers prepare the plan, execute and review each task, accept results, handle revision feedback, report progress, and finalize the run.

`llm/gateway.py` uses the official OpenAI SDK, owns JSON validation/repair and transient retry admission, and records reported usage. `llm/roles.py` supplies independently resolved clients to the roles. Replanning uses the planner assignment.

`tools/search.py` provides the frozen corpus and optional Brave Search adapter. `fetch.py` retrieves bounded public HTML/text, validates addresses/redirects, and extracts visible text. `evidence.py` registers source provenance and validates exact excerpt locations; `registry.py` dispatches typed actions and prevents fetching unobserved URLs.

`data/research/corpus.json` contains synthetic dated sources and scenario metadata. `tests/` blocks sockets and uses fake clients. `scripts/evaluate.py` runs explicitly scripted offline comparisons; `verify_live.py` separately invokes real configured providers and source retrieval. The old graph runner, graph nodes, order/tracking/policy tools, and their domain tests have been retired.

`outputs/<run_id>/` contains ignored `brief.md`, `manifest.json`, and `events.jsonl` files. Selected non-secret examples are copied into `docs/examples/` for review. Historical version-one documents and results do not describe current runtime behavior.


The agent folder was reorganized by responsibility on 2026-12-13. The root runner coordinates roles; runtime modules provide shared state and limits. Role prompts remain together in `agent/prompts.py`. Package initializers do not import orchestration eagerly.
