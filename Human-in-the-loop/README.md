# Human-in-the-loop approval system

A DeepSeek-backed customer support workflow with human approval before protected tool calls and final delivery. A shared approval service also supports ordinary scripts before launch and at explicit internal checkpoints.

Current status: Stages 1–5 are implemented with local SQLite persistence,
simulated side effects, and offline tests. Live provider validation is
optional and requires `DEEPSEEK_API_KEY`. The local page starts the
approval-gated order-support workflow.

## Example requests

These example requests use the approval-gated support workflow:

| Request | Approval points |
| --- | --- |
| “Check the status of order ORDER-123 and draft a reply.” | Approve the lookup; the draft is then shown for approval before simulated delivery. |
| “Look up order ORDER-456 and tell me whether it has shipped.” | Approve the order lookup before it runs. |
| “Prepare and send a reply about order ORDER-123.” | Approve the lookup, then separately approve the final reply before simulated delivery. |

The local page requires an order ID such as `ORDER-123` and advances through
the approval checkpoints in the browser.

## Documentation

- [Implementation plan](docs/implementation-plan.md): scope, workflows, architecture, and acceptance criteria.
- [Implementation checklist](docs/todo.md): detailed stages and tasks.
- [Project structure](docs/project-structure.md): folder responsibilities and implementation boundaries.

## Planned stack

Python, FastAPI, DeepSeek, LangChain, LangGraph, and SQLite for local persistence. The review interface will be served by the backend. Stage 1 pins the compatible package versions in `pyproject.toml`.

The first implementation stage is provider validation with mock orders. All delivery actions remain simulated for the MVP.

See [Stage 1 validation](docs/stage1.md) for setup, mock data, and provider
validation instructions.
See [Stage 2 approvals](docs/stage2.md) for the SQLite approval service and
local review interface.
See [Stage 3 workflow](docs/stage3.md) for the two-checkpoint support flow.
See [Stage 4 scripts](docs/stage4.md) for launch and internal-checkpoint
approval examples.
See [Stage 5 recovery](docs/stage5.md) for restart handling and MVP operations.

## Functional organization

- `src/hitl/features/approvals/`: common human review and decision rules.
- `src/hitl/features/support/`: LangChain agent, LangGraph workflow, support tools, and framework approval adapters.
- `src/hitl/features/scripts/`: approval before script launch and checkpoints inside cooperating scripts.
- `src/hitl/shared/`: DeepSeek integration and persistence infrastructure.
- `src/hitl/app/` and `src/hitl/web/`: backend entry points and the shared review interface.
