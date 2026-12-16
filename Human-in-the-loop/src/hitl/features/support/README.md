# Customer support workflow

Owns the order-status demonstration, from the initial request through approved simulated delivery.

| Folder | Function |
| --- | --- |
| `langchain/` | Propose order lookup arguments and draft a reply with the DeepSeek-backed agent. |
| `langgraph/` | Orchestrate lookup and reply approvals, resume the workflow, and coordinate simulated delivery. |
| `tools/` | Implement mock order lookup and simulated message delivery. |
| `adapters/` | Translate framework interruptions and decisions to and from the shared approval contract. |

Use `features/approvals/` for review rules and `shared/` for provider and storage infrastructure. Keep ordinary script execution outside this feature.

The local page starts this workflow with **Start order support**. It requires an order ID and pauses for approval before lookup and simulated delivery.
