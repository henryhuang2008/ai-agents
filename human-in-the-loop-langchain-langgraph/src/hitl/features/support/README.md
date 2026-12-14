# Customer support workflow

Owns the order-status demonstration, from the initial request through approved simulated delivery.

| Folder | Function |
| --- | --- |
| `langchain/` | Assemble the DeepSeek-backed agent and approval middleware before order lookup. |
| `langgraph/` | Orchestrate the agent, interrupt for final-response approval, and coordinate delivery. |
| `tools/` | Implement mock order lookup and simulated message delivery. |
| `adapters/` | Translate framework interruptions and decisions to and from the shared approval contract. |

Use `features/approvals/` for review rules and `shared/` for provider and storage infrastructure. Keep ordinary script execution outside this feature.

Implementation starts with mock tools in Stage 1 and the complete workflow in Stage 3 of the [checklist](../../../../docs/todo.md). No implementation code exists yet.
