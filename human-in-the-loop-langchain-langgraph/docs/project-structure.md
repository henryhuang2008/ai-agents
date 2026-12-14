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
|       |-- app/
|       |   `-- api/
|       |-- features/
|       |   |-- approvals/
|       |   |-- support/
|       |   |   |-- langchain/
|       |   |   |-- langgraph/
|       |   |   |-- tools/
|       |   |   `-- adapters/
|       |   `-- scripts/
|       |       |-- launch/
|       |       `-- checkpoints/
|       |-- shared/
|       |   |-- deepseek/
|       |   `-- persistence/
|       `-- web/
|           |-- templates/
|           `-- static/
|-- examples/
|   |-- script_launch/
|   `-- script_checkpoints/
|-- fixtures/
|   `-- orders/
|-- migrations/
|-- tests/
|   |-- unit/
|   |-- integration/
|   `-- acceptance/
`-- var/
    |-- data/
    `-- logs/
```

## Application responsibilities

| Directory | Planned responsibility | First used |
| --- | --- | --- |
| `src/hitl/app/` | Backend composition, configuration, startup, and eventual application entry point. | Stage 1. |
| `src/hitl/app/api/` | Workflow submission, status, approval inspection, and decision endpoints. | Stage 2. |
| `src/hitl/features/approvals/` | Shared approval records, lifecycle rules, proposal versions, and decision validation. | Stage 2. |
| `src/hitl/features/support/langchain/` | DeepSeek-backed agent and protected-tool middleware for the first checkpoint. | Stage 3. |
| `src/hitl/features/support/langgraph/` | Support workflow state, routing, final-response interruption, and delivery coordination. | Stage 3. |
| `src/hitl/features/support/tools/` | Mock order lookup and simulated delivery, separate from agent wiring. | Stages 1 and 3. |
| `src/hitl/features/support/adapters/` | Map framework interruptions to shared approvals and decisions to the appropriate resume inputs. | Stage 3. |
| `src/hitl/features/scripts/` | Framework-independent runner coordination and persisted script progress. | Stage 4. |
| `src/hitl/features/scripts/launch/` | Script registration, approved invocation matching, and process launch. | Stage 4. |
| `src/hitl/features/scripts/checkpoints/` | Explicit script checkpoints and continuation from saved steps. | Stage 4. |
| `src/hitl/shared/deepseek/` | Provider settings and model client construction; instantiated only by LLM-dependent paths. | Stage 1. |
| `src/hitl/shared/persistence/` | Application record storage, transaction boundaries, execution claims, and framework checkpoint configuration. | Stage 2. |
| `src/hitl/web/templates/` | Backend-served review list, approval detail, and workflow status pages. | Stage 2. |
| `src/hitl/web/static/` | Review interface styling and browser assets. | Stage 2. |

`hitl` is the planned Python package name. Package metadata, initialization modules, and the application entry point will be added during implementation rather than as empty executable stubs. Feature folders contain short README guides; the tree omits these and directory placeholders for readability.

## Supporting directories

| Directory | Planned contents |
| --- | --- |
| `examples/script_launch/` | A fixed demonstration script registered for approval before execution. |
| `examples/script_checkpoints/` | A cooperating script with explicit lookup and delivery checkpoints. |
| `fixtures/orders/` | Mock orders and representative missing-order or failure scenarios. |
| `migrations/` | Versioned migrations for application-owned tables. Framework checkpoint tables remain managed by the selected integration. |
| `tests/unit/` | Focused checks for approval transitions, proposal matching, and decision validation. |
| `tests/integration/` | Storage, provider integration, framework resume behavior, and script runner checks. |
| `tests/acceptance/` | End-to-end approval, rejection, restart, and duplicate-execution scenarios. |
| `var/data/` | Local runtime databases and saved execution artifacts; contents are ignored by version control. |
| `var/logs/` | Local runtime logs; contents are ignored by version control. |

## Dependency boundaries

- Keep `features/approvals/` independent of LangChain and LangGraph. Framework-specific interruption and resume formats belong in `features/support/adapters/`.
- Keep `features/scripts/` independent of `features/support/`, LangChain, LangGraph, and DeepSeek. Its demonstration must work without an LLM API key.
- Both support and scripts use the shared approval contract and storage interfaces. Neither should depend on the other's execution logic.
- Keep shared infrastructure independent of feature implementations. Load framework-specific checkpoint dependencies only when starting framework workflows, so script-only execution does not require them.
- Let the backend coordinate decisions and continuations. The browser displays proposals and submits decisions; it does not call DeepSeek or execute protected actions.
- Keep DeepSeek credentials in backend configuration. Add a placeholder environment configuration example during Stage 1; do not commit actual credentials.
- Separate persistent application records from framework-managed checkpoint tables, even when both use SQLite.
- Keep mock fixtures separate from runtime data. A fresh demonstration should not depend on a previously created local database.

## Next steps

Follow [Stage 1 in the checklist](todo.md#stage-1-deepseek-and-project-foundation) to choose dependencies, establish configuration, prepare mock orders, and validate DeepSeek tool calling. Add files to the relevant directories as each stage is implemented.
