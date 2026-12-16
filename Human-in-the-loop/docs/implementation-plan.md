# Human-in-the-loop approval system: implementation plan

Status: Stages 1–5 implemented with local SQLite persistence, simulated side
effects, and offline acceptance coverage. Live provider validation remains
opt-in and requires `DEEPSEEK_API_KEY`.

## 1. Objective and scope

Build a small application that uses DeepSeek as its LLM provider and supports human approval in three places:

1. Before a LangChain agent executes a protected tool.
2. At an explicit checkpoint in a LangGraph workflow.
3. Before an ordinary script runs, or before a protected step inside a cooperating script.

Use one approval screen and one application approval database across these execution methods. Start with Approve and Reject decisions. Editing proposals, multiple reviewers per checkpoint, and parallel approval chains are outside the MVP.

## 2. Demonstration scenario

Use a customer support request: “Check the status of order 123 and prepare a reply.” Begin with mock order data and simulated message delivery.

### Example requests and approval policy

Any protected order lookup requires approval before the tool runs. Simulated delivery of a customer reply requires a separate approval.

| Example request | Expected handling |
| --- | --- |
| “Check the status of order ORDER-123 and draft a reply.” | Approve the order lookup before it runs, then approve the final reply before simulated delivery. |
| “Look up order ORDER-456 and tell me whether it has shipped.” | Approve the order lookup before it runs. |
| “Prepare and send a reply about order ORDER-123.” | Approve the order lookup, then separately approve the final reply before simulated delivery. |

### LangChain and LangGraph workflow

| Step | Owner | Behavior |
| --- | --- | --- |
| Receive request | Application | Create a workflow ID and save the customer request. |
| Prepare order lookup | DeepSeek through LangChain | Select the order lookup tool and propose its arguments. |
| Checkpoint 1: tool approval | LangGraph workflow interrupt | Pause before lookup. Show the tool name, order ID, and reason for access. |
| Run lookup | Application tool | Execute the exact approved lookup and return mock order details. |
| Draft reply | DeepSeek through LangChain | Use the returned order details to prepare a customer response. |
| Checkpoint 2: response approval | LangGraph interrupt | Pause after the agent finishes and before delivery. Show the complete proposed reply. |
| Deliver and finish | Application | Deliver the approved reply through the simulated sender and save the outcome. |

Rejecting at either checkpoint ends the request without executing the rejected action. A rejected tool request must stop the workflow rather than allow the agent to keep requesting the same access.

The normal demonstration has exactly two approval checkpoints. Limit the agent to one order lookup for this scenario. If a proposal changes, a fresh approval is required for the changed action.

### Ordinary script workflow

Provide two integration options:

| Option | Workflow | Integration requirement |
| --- | --- | --- |
| Approval before launch | Register a script and arguments, request approval, then launch it after approval. | Use a runner around an existing script; internal modifications are usually unnecessary. |
| Approval inside a script | Save completed work, request approval for the next protected step, then continue after approval. | Divide the script into explicit resumable steps and connect those steps to the approval service. |

For the script demonstration, use the same support scenario without LangChain or LangGraph: prepare a lookup, request approval, retrieve mock order data, prepare a fixed reply, request approval, and simulate delivery. This path requires no LLM; an optional DeepSeek call can be added later without changing the approval mechanism.

An arbitrary unmodified script cannot reliably pause and resume at any line. Pre-launch approval controls the whole invocation; internal checkpoints require cooperation from the script. Capture the script version and exact arguments when requesting launch approval. Changes invalidate that approval.

## 3. Proposed architecture

| Component | Responsibility | MVP choice |
| --- | --- | --- |
| Backend | Start workflows, expose review actions, and coordinate execution. | Python with FastAPI. |
| DeepSeek integration | Reason about the request, choose the approved tool path, and draft the reply. | LangChain integration using DeepSeek's supported API. |
| LangChain agent | Propose the order lookup using the configured model and tool schema. | One agent and one protected tool. |
| LangGraph workflow | Orchestrate the agent, final review, and simulated delivery. | Explicit nodes with durable checkpointing. |
| Approval service | Store pending actions, validate decisions, and route approved work to the correct runner. | Shared application service. |
| Script runner | Launch approved scripts or resume their next saved step. | One local runner with persisted step state. |
| Review interface | List pending requests and show details with Approve and Reject buttons. | Simple browser interface served by the backend. |
| Persistence | Save approvals, workflow metadata, checkpoints, script progress, and audit events. | Local SQLite; PostgreSQL when deploying with multiple workers. |

The approval service coordinates the shared review experience. LangGraph interrupts the support workflow at protected steps; its SQLite checkpointer preserves state while a reviewer decides. Framework-specific adapters translate decisions into resume inputs; the script adapter schedules the next permitted step.

Source folders are grouped by function under `src/hitl/features/`: `approvals/`, `support/`, and `scripts/`. DeepSeek and storage infrastructure live under `src/hitl/shared/`. See [Project structure](project-structure.md) for the complete layout and ownership boundaries.

## 4. DeepSeek configuration and validation

- Keep the API key on the backend and outside source control.
- Make the provider endpoint and model name configurable. Choose a currently supported model with tool calling for the agent workflow.
- Before building the complete workflow, verify one plain response, one structured tool call, and one response after returning a tool result using the selected LangChain integration.
- Confirm that the agent pauses before the actual tool implementation executes. Model-generated requests are proposals and never count as human approval.
- Use a small request budget and bounded retries for the demonstration. Save failures so a provider outage does not lose an already pending review.
- Send DeepSeek only the context needed for the support task. Keep credentials and unrelated records out of model inputs and logs.

Record the validated integration package and model in the project documentation during implementation. Avoid assuming that every DeepSeek model exposes identical tool-calling behavior.

## 5. Approval contract

Each approval request should contain:

| Field | Purpose |
| --- | --- |
| Approval ID | Unique identifier for the pending decision. |
| Workflow ID | Connect the approval to the customer request or script run. |
| Execution type | Identify LangChain tool, LangGraph checkpoint, script launch, or script step. |
| Checkpoint and proposal version | Identify the exact stage and revision under review. |
| Proposed action and payload | Store the tool arguments, reply text, or script invocation that will be approved. |
| Resume reference | Link to the framework thread and interruption, or the script run and saved step. |
| Status | Pending, approved, or rejected. |
| Reviewer and timestamps | Record who decided and when. |
| Decision note | Optional explanation for approval or rejection. |

The backend must validate the reviewer and current status before accepting a decision. Accept only one decision for a pending approval, including when two browser sessions act at the same time.

Save the decision before scheduling continuation. Use a durable execution record so an approved action can be picked up after a restart. Do not hold a database transaction open while waiting for a human or an external service.

Approval applies only to the saved proposal version and exact action. A changed order ID, response, script version, or argument requires another review. The UI must render proposed content as text rather than treating it as executable content.

## 6. Persistence and resumption

Use SQLite for a single-machine MVP. Keep application records and LangGraph checkpoint tables logically separate; they can use the same database engine. Framework-managed tables should be managed by the selected checkpointer integration.

Persist these categories:

- Workflow records: original request, current phase, execution status, and result.
- Approval records: proposed action, decision, reviewer, and relevant versions.
- LangGraph checkpoints: agent state, workflow progress, and pending interruptions.
- Script progress: completed steps, saved outputs, next step, script version, and approved invocation.
- Execution and audit records: decision events, scheduled continuations, attempts, and action outcomes.

Use one stable thread ID per LangGraph workflow. Verify that the nested LangChain agent inherits durable checkpointing and that each pending framework interruption maps to the correct approval record.

A waiting workflow must not depend on a browser tab, open HTTP request, or process memory. After restart, the review screen should still show pending approvals, and the runner should recover approved work that has not completed.

Execution retries must not repeat completed side effects. Use action-specific idempotency keys where supported. If a real external service cannot confirm whether an action succeeded, surface the uncertainty for reconciliation before retrying.

## 7. Review experience

The pending list shows workflow ID, checkpoint, action summary, and creation time. The detail view shows the original request and exact proposed action with Approve and Reject buttons.

After a decision, show whether the workflow is continuing, waiting at its next checkpoint, completed, rejected, or failed. Keep decision status separate from execution status: approving an action does not prove that it executed successfully.

For a private local demonstration, use one configured reviewer identity. Before shared deployment, add authentication and enforce reviewer authorization on the backend.

## 8. Delivery phases

| Phase | Deliverable | Completion condition |
| --- | --- | --- |
| 1. Confirm provider compatibility | Validated DeepSeek connection and tool-calling integration. | The selected model completes a tool-call exchange against mock data. |
| 2. Build shared approvals | Persistent approval records and one review screen. | Approve and Reject decisions are recorded once and survive restart. |
| 3. Add framework workflow | LangChain tool approval followed by LangGraph response approval. | Both pauses occur in sequence; no lookup or delivery happens before its approval. |
| 4. Add script support | Pre-launch wrapper and one resumable script demonstration. | Scripts use the same review screen without requiring either framework. |
| 5. Verify recovery | Durable continuation, duplicate protection, and failure visibility. | Restart and repeated submissions do not lose decisions or duplicate simulated delivery. |

Complete phases 1–3 before expanding the script integrations. Keep all side effects simulated until the approval and recovery behavior is verified.

Validated implementation details: the DeepSeek integration uses the
OpenAI-compatible endpoint through `langchain-openai`; framework checkpoints use
`langgraph-checkpoint-sqlite`; application records use the shared SQLite
database; and script checkpoints use explicit persisted steps. The review
service remains single-reviewer and local-only until authentication and
authorization are added.

## 9. Acceptance checks

| Scenario | Expected result |
| --- | --- |
| Ask for a specific order status | Pause for approval before the order lookup. |
| Ask to send a reply about an order | Require approval for the lookup and a separate approval for the final reply before simulated delivery. |
| Approve the protected tool | The exact approved lookup runs, and the agent prepares a reply. |
| Reject the protected tool | No lookup occurs, and the workflow ends as rejected. |
| Approve the final reply | The saved approved reply is delivered once through the simulator. |
| Reject the final reply | No delivery occurs. |
| Restart while waiting | The pending request remains visible and can resume correctly. |
| Restart after approval but before continuation | The runner recovers the approved work. |
| Submit the same decision twice | Only one decision and continuation are accepted. |
| Change an approved proposal | Execution requires a new approval for the revised proposal. |
| DeepSeek fails | The workflow reports the failure without bypassing review. |
| Approve or reject a script launch | Only the approved saved script invocation can start. |
| Resume a script checkpoint | The next approved step runs without repeating completed steps. |

## 10. MVP boundaries

The first version includes DeepSeek, a single protected order lookup, one final-response checkpoint, a shared approval screen, SQLite persistence, script launch approval, and one script with explicit internal checkpoints.

Defer multi-reviewer approval policies, proposal editing, parallel branches, distributed workers, real customer messaging, payments, and arbitrary execution of uploaded scripts. This keeps the project focused on a few dependable approval checkpoints.
