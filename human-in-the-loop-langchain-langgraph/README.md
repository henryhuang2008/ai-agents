# Human-in-the-loop approval system

A planned DeepSeek-backed customer support workflow with human approval before a LangChain tool call and before final delivery in LangGraph. A shared approval service will also support ordinary scripts before launch and at explicit internal checkpoints.

Current status: project structure and planning documents only. There is no runnable application, installed dependency set, or implementation code yet.

## Documentation

- [Implementation plan](docs/implementation-plan.md): scope, workflows, architecture, and acceptance criteria.
- [Implementation checklist](docs/todo.md): detailed stages and tasks.
- [Project structure](docs/project-structure.md): folder responsibilities and implementation boundaries.

## Planned stack

Python, FastAPI, DeepSeek, LangChain, LangGraph, and SQLite for local persistence. The review interface will be served by the backend. Specific package versions will be selected and validated in Stage 1.

The first implementation stage is provider validation with mock orders. All delivery actions remain simulated for the MVP.

## Functional organization

- `src/hitl/features/approvals/`: common human review and decision rules.
- `src/hitl/features/support/`: LangChain agent, LangGraph workflow, support tools, and framework approval adapters.
- `src/hitl/features/scripts/`: approval before script launch and checkpoints inside cooperating scripts.
- `src/hitl/shared/`: DeepSeek integration and persistence infrastructure.
- `src/hitl/app/` and `src/hitl/web/`: backend entry points and the shared review interface.
