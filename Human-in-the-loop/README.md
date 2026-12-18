# Human-in-the-loop approval system

A DeepSeek-backed customer support workflow with human approval before protected tool calls and final delivery. A shared approval service also supports ordinary scripts before launch and at explicit internal checkpoints.

Current status: Stages 1–5 are implemented with local SQLite persistence,
simulated side effects, and offline tests. Live provider validation is
optional and requires `DEEPSEEK_API_KEY`. The terminal script starts the
approval-gated order-support workflow.

## Example requests

These example requests use the approval-gated support workflow:

| Request | Approval points |
| --- | --- |
| “Check the status of order ORDER-123 and draft a reply.” | Approve the lookup; the draft is then shown for approval before simulated delivery. |
| “Look up order ORDER-456 and tell me whether it has shipped.” | Approve the order lookup before it runs. |
| “Prepare and send a reply about order ORDER-123.” | Approve the lookup, then separately approve the final reply before simulated delivery. |

Run the terminal script with an order ID such as `ORDER-123`; it pauses at
approval checkpoints and reads decisions from the command line.

## Documentation

- [Implementation plan](docs/implementation-plan.md): scope, workflows, architecture, and acceptance criteria.
- [Implementation checklist](docs/todo.md): detailed stages and tasks.
- [Project structure](docs/project-structure.md): folder responsibilities and implementation boundaries.

## Planned stack

Python, FastAPI, DeepSeek, LangChain, LangGraph, and SQLite for local persistence. The terminal interface uses approval checkpoints and SQLite persistence. Stage 1 pins the compatible package versions in `pyproject.toml`.

The first implementation stage is provider validation with mock orders. All delivery actions remain simulated for the MVP.

See [Stage 1 validation](docs/stage1.md) for setup, mock data, and provider
validation instructions.
See [Stage 2 approvals](docs/stage2.md) for the SQLite approval service and
terminal review interface.
See [Stage 3 workflow](docs/stage3.md) for the two-checkpoint support flow.
See [Stage 4 scripts](docs/stage4.md) for launch and internal-checkpoint
approval examples.
See [Stage 5 recovery](docs/stage5.md) for restart handling and MVP operations.

## Functional organization

- `src/hitl/approvals/`: common human review and decision rules.
- `src/hitl/support/`: support agent, LangGraph workflow, and mock orders.
- `src/hitl/scripts/`: script launch and checkpoint approvals.
- `src/hitl/infrastructure/`: provider, database, and recovery infrastructure.
- `src/hitl/service/`: command handlers and application service orchestration.
- `src/hitl/main.py`: Terminal entry point and workflow orchestration.
