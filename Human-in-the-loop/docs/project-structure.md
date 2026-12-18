# Project structure

The application is organized by function: shared approvals, the support workflow, and ordinary script execution. DeepSeek and storage infrastructure are grouped separately. Empty directories contain a `.gitkeep` placeholder so they can be retained in version control. No Python modules, executable scripts, web pages, database migrations, or tests are implemented yet.

## Directory layout

```text
human-in-the-loop-langchain-langgraph/
|-- README.md
|-- .gitignore
|-- docs/
|   |-- implementation-plan.md
|   |-- todo.md
|   `-- project-structure.md
|-- src/
|   `-- hitl/
|       |-- main.py
|       |-- config.py
|       |-- approvals/
|       |   `-- service.py
|       |-- support/
|       |   |-- agent.py
|       |   |-- orders.py
|       |   `-- workflow.py
|       |-- scripts/
|       |   |-- launch.py
|       |   `-- checkpoints.py
|       |-- infrastructure/
|       |   |-- database.py
|       |   |-- deepseek.py
|       |   `-- recovery.py
|       `-- service/
|           |-- common.py
|           |-- support.py
|           `-- approvals.py
|-- examples/
|   |-- script_launch/
|   `-- script_checkpoints/
|-- mock_data/
|   `-- orders/
|-- db/
|-- logs/
|-- migrations/
|-- tests/
|   |-- unit/
|   |-- integration/
|   `-- acceptance/
```

## Application responsibilities

| Directory | Planned responsibility | First used |
| --- | --- | --- |
| `src/hitl/main.py` | Terminal application entry point and workflow orchestration. | Stage 2. |
| `src/hitl/config.py` | Environment and runtime settings. | Stage 1. |
| `src/hitl/service/` | Command handlers and application service orchestration. | Stage 2. |
| `src/hitl/approvals/` | Shared approval records, lifecycle rules, proposal versions, and decision validation. | Stage 2. |
| `src/hitl/support/` | Support agent, workflow, and mock orders. | Stages 1 and 3. |
| `src/hitl/scripts/` | Script launch and checkpoint runners. | Stage 4. |
| `src/hitl/infrastructure/` | SQLite persistence, recovery, and DeepSeek provider integration. | Stages 1 and 2. |

`hitl` is the planned Python package name. Package metadata, initialization modules, and the application entry point will be added during implementation rather than as empty executable stubs. Feature folders contain short README guides; the tree omits these and directory placeholders for readability.

## Supporting directories

| Directory | Planned contents |
| --- | --- |
| `examples/script_launch/` | A fixed demonstration script registered for approval before execution. |
| `examples/script_checkpoints/` | A cooperating script with explicit lookup and delivery checkpoints. |
| `mock_data/orders/` | Mock orders and representative missing-order or failure scenarios. |
| `migrations/` | Versioned migrations for application-owned tables. Framework checkpoint tables remain managed by the selected integration. |
| `tests/unit/` | Focused checks for approval transitions, proposal matching, and decision validation. |
| `tests/integration/` | Storage, provider integration, framework resume behavior, and script runner checks. |
| `tests/acceptance/` | End-to-end approval, rejection, restart, and duplicate-execution scenarios. |
| `db/` | Local runtime databases and saved execution artifacts; contents are ignored by version control. |
| `logs/` | Local runtime logs; contents are ignored by version control. |

## Dependency boundaries

- Keep `approvals.py` independent of LangChain and LangGraph.
- Keep script modules independent of support, LangChain, LangGraph, and DeepSeek. Their demonstrations must work without an LLM API key.
- Both support and scripts use the shared approval contract and storage interfaces. Neither should depend on the other's execution logic.
- Keep shared infrastructure independent of feature implementations. Load framework-specific checkpoint dependencies only when starting framework workflows, so script-only execution does not require them.
- Let the terminal entry point coordinate decisions and continuations. The terminal displays proposals and submits decisions; it does not execute protected actions without approval.
- Keep DeepSeek credentials in backend configuration. Add a placeholder environment configuration example during Stage 1; do not commit actual credentials.
- Separate persistent application records from framework-managed checkpoint tables, even when both use SQLite.
- Keep mock data separate from runtime data. A fresh demonstration should not depend on a previously created local database.

## Next steps

Follow [Stage 1 in the checklist](todo.md#stage-1-deepseek-and-project-foundation) to choose dependencies, establish configuration, prepare mock orders, and validate DeepSeek tool calling. Add files to the relevant directories as each stage is implemented.
