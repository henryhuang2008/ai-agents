# Implementation checklist

Companion documents: [Implementation plan](implementation-plan.md) and [Project structure](project-structure.md).

Status: project directories and documentation exist; application implementation has not started. Only scaffold creation is complete. Complete stages in order and mark items done only after their completion criteria have been verified.

## Scope and stage overview

Build one support workflow using DeepSeek, with one LangChain tool approval and one LangGraph final-response approval. Reuse the approval service for ordinary scripts, both before launch and at explicit internal checkpoints.

| Stage | Deliverable | Depends on |
| --- | --- | --- |
| 1. DeepSeek and project foundation | Verified model integration and mock support data. | None. |
| 2. Shared approval service | Persistent decisions, continuation records, and a review screen. | Stage 1. |
| 3. LangChain and LangGraph workflow | Two sequential approval checkpoints with simulated delivery. | Stages 1–2. |
| 4. Ordinary script approvals | Pre-launch approval and a resumable script demonstration. | Stage 2; implement after Stage 3. |
| 5. Recovery and MVP acceptance | Verified restart behavior, duplicate protection, and operating instructions. | Stages 1–4. |

## Stage 1: DeepSeek and project foundation

### Tasks

- [x] Create the planned source, example, fixture, migration, test, and runtime directories and document their responsibilities.
- [x] Group source folders by function: shared approvals, support workflow, script execution, shared infrastructure, and application interface.
- [ ] Choose compatible FastAPI, LangChain, LangGraph, DeepSeek integration, and SQLite checkpointer packages.
- [ ] Record the chosen package versions and supported local Python version.
- [ ] Define backend configuration for the DeepSeek API key, endpoint, model name, database location, request timeout, and retry limits.
- [ ] Provide configuration instructions with placeholder credentials; exclude actual keys and local database files from source control.
- [ ] Select a currently supported DeepSeek model that supports the tool-calling exchange required by this project.
- [ ] Prepare mock orders, including a valid order, an unknown order, and a simulated lookup failure.
- [ ] Define the demonstration input: check an order and draft a customer reply.
- [ ] Verify a plain DeepSeek response using the chosen integration.
- [ ] Verify that DeepSeek proposes a structured order-lookup call with valid arguments.
- [ ] Verify that DeepSeek can consume the mock tool result and draft a response.
- [ ] Set a bounded tool-call and model-request budget so the demonstration cannot loop indefinitely.
- [ ] Record the validated provider configuration and any integration limitations.

### Completion criteria

- [ ] One mock tool-call exchange completes using the configured DeepSeek model.
- [ ] Missing credentials and provider failures produce clear errors without exposing secrets.
- [ ] No real order system or customer delivery service is connected.

## Stage 2: Shared approval service

### 2.1 Persistence and state

- [ ] Define workflow records with request data, execution type, current phase, status, timestamps, and outcome.
- [ ] Define approval records with workflow ID, checkpoint, proposal version, exact action payload, resume reference, and decision details.
- [ ] Keep approval statuses limited to pending, approved, and rejected for the MVP.
- [ ] Define workflow statuses separately: created, running, waiting for approval, completed, rejected, and failed.
- [ ] Define durable continuation records with the approved action reference, execution status, attempt information, and result.
- [ ] Define audit events for approval creation, decisions, execution attempts, completion, and failure.
- [ ] Add SQLite storage and a repeatable schema initialization or migration process.
- [ ] Enforce uniqueness for a checkpoint's proposal version to prevent duplicate pending requests on retries.

### 2.2 Approval lifecycle

- [ ] Create an approval request from a saved proposed action.
- [ ] Accept Approve or Reject only while the approval remains pending.
- [ ] Associate decisions with the configured local reviewer identity and a timestamp.
- [ ] Save an accepted decision and its durable continuation intent atomically.
- [ ] Ensure repeated or competing submissions cannot create multiple accepted decisions or continuations.
- [ ] Validate that the approved proposal version and payload still match before execution.
- [ ] Require fresh approval when the proposed action changes; prevent an older approval from authorizing the replacement.
- [ ] Route rejected decisions to workflow termination without executing the rejected action.
- [ ] Define the adapter boundary for resuming a framework interruption or scheduling a script step.

### 2.3 Backend and review interface

- [ ] Provide backend operations to start a workflow, view its status, list approvals, inspect an approval, and submit a decision.
- [ ] Build a pending list showing workflow ID, checkpoint, action summary, and creation time.
- [ ] Build a detail view showing the original request, exact action payload, and Approve/Reject controls.
- [ ] Render proposed responses, arguments, and script information as text.
- [ ] Display decision history and execution status separately.
- [ ] Refresh the view after a decision so the reviewer can see the next checkpoint or final outcome.
- [ ] Document the single-reviewer local setup and the requirement for backend authentication and authorization before shared deployment.

### Completion criteria

- [ ] A mock approval can be created, reviewed, approved, or rejected through the interface.
- [ ] Pending requests and saved decisions remain available after restarting the backend.
- [ ] Repeating a decision does not schedule another continuation.
- [ ] This shared service can store approvals without importing framework-specific decision formats into its core contract.

## Stage 3: LangChain and LangGraph workflow

### 3.1 LangChain tool checkpoint

- [ ] Build one DeepSeek-backed agent with one protected order-lookup tool.
- [ ] Configure human-in-the-loop middleware to pause before tool execution.
- [ ] Translate the middleware interruption into a shared approval request containing the tool name and exact order ID.
- [ ] Persist the framework resume reference associated with that request.
- [ ] Translate an approved decision into the middleware's required resume format.
- [ ] Stop the workflow after a rejected tool decision; prevent repeated requests for the denied lookup.
- [ ] Record tool execution and output so its timing can be checked against the approval decision.
- [ ] Allow the agent to draft a response from the approved lookup result.

### 3.2 LangGraph response checkpoint

- [ ] Define the workflow phases: receive request, run agent, review response, simulate delivery, finish.
- [ ] Assign a stable workflow/thread ID at creation.
- [ ] Configure durable SQLite checkpointing and verify that the nested agent inherits it.
- [ ] Add an explicit interruption after drafting and before delivery.
- [ ] Save the exact proposed reply and map the interruption to the shared approval service.
- [ ] Resume the correct interruption after the reviewer decides.
- [ ] Deliver only the saved approved reply through the simulator.
- [ ] End a rejected response review without simulated delivery.
- [ ] Track approval completion separately from delivery completion or failure.

### Completion criteria

- [ ] The normal demonstration pauses exactly twice: before lookup and before delivery.
- [ ] No lookup occurs before the first approval; no delivery occurs before the second approval.
- [ ] Rejecting either checkpoint ends the request without executing its protected action.
- [ ] Both checkpoints appear in the same review interface with correct payloads and history.
- [ ] A restart at either pending checkpoint still allows the correct workflow to resume.

## Stage 4: Ordinary script approvals

### 4.1 Approval before script launch

- [ ] Register a fixed local demonstration script with the runner.
- [ ] Capture the script identity, version or content hash, exact arguments, and required execution context before requesting approval.
- [ ] Display the saved invocation in the shared review interface.
- [ ] Launch only the approved invocation, after confirming the script and arguments still match.
- [ ] Reject changed invocations and require a new approval.
- [ ] Record launch status, exit status, and relevant output without exposing credentials.
- [ ] Prevent repeated approval submissions from launching another instance of the same invocation.

### 4.2 Approval inside a cooperating script

- [ ] Divide the support demonstration into explicit steps with saved inputs and outputs.
- [ ] Add a checkpoint before mock order lookup.
- [ ] Prepare a fixed reply after lookup, without requiring an LLM.
- [ ] Add a second checkpoint before simulated delivery.
- [ ] Save completed steps and the next step before returning control to the runner.
- [ ] Resume from saved progress after approval rather than restarting the entire script.
- [ ] Stop the run after a rejected checkpoint.
- [ ] Keep the script integration independent of LangChain and LangGraph imports.

### Completion criteria

- [ ] The pre-launch example runs only after its invocation is approved.
- [ ] The internal-checkpoint example pauses twice using the same review screen as the framework workflow.
- [ ] The script resumes after a backend or runner restart without repeating completed steps.
- [ ] The script demonstration works without a DeepSeek API key.
- [ ] Documentation explains that internal checkpoints require explicit resumable steps; unmodified scripts support pre-launch approval only.

## Stage 5: Recovery and MVP acceptance

### 5.1 Durable continuation and failures

- [ ] On startup, discover pending reviews and approved continuation records that have not completed.
- [ ] Reconcile framework interruptions with approval records when a restart occurs between checkpoint persistence and approval registration.
- [ ] Prevent multiple execution attempts from claiming the same action concurrently.
- [ ] Use a durable action identifier and make simulated delivery idempotent across restarts.
- [ ] Verify that workflow replay does not repeat completed lookup, delivery, or script steps.
- [ ] Show provider errors, tool errors, script failures, and delivery failures with their workflow IDs.
- [ ] Bound retries and ensure retries never bypass an approval or reuse approval for a changed proposal.
- [ ] Define how to report an uncertain external action outcome before enabling real integrations later.

### 5.2 Acceptance scenarios

- [ ] Approve both framework checkpoints and confirm one simulated delivery.
- [ ] Reject the LangChain tool and confirm that no lookup or delivery occurs.
- [ ] Approve the tool, reject the LangGraph response, and confirm that no delivery occurs.
- [ ] Restart while waiting at each framework checkpoint and resume successfully.
- [ ] Restart after approval but before continuation and recover the approved action.
- [ ] Repeat a decision and submit competing decisions; confirm only one continuation is accepted.
- [ ] Change an action payload or proposal version and confirm that prior approval cannot authorize it.
- [ ] Simulate a DeepSeek outage and confirm that saved state and reviews remain available.
- [ ] Approve and reject script launches and internal checkpoints.
- [ ] Change the script version or arguments after approval and confirm that execution is blocked pending a fresh review.
- [ ] Restart a script between steps and confirm that completed actions are not repeated.

### 5.3 Operating documentation

- [ ] Document setup, provider configuration, database initialization, and local startup.
- [ ] Document how to run the framework workflow, pre-launch script example, and internal-checkpoint script example.
- [ ] Explain each review screen and the difference between approval status and execution status.
- [ ] Document restart recovery, failure inspection, and how uncertain outcomes should be reconciled.
- [ ] Document database backup and local demonstration reset procedures.
- [ ] Update the implementation plan with validated dependencies, provider details, and any actual design changes.

### Completion criteria

- [ ] All acceptance scenarios pass with recorded results.
- [ ] A new developer can follow the documentation to demonstrate all three execution paths locally.
- [ ] The MVP requires no real customer delivery, payment system, or distributed worker infrastructure.

## Deferred work

These items are outside the MVP and should not block the stages above:

- Multi-reviewer or departmental approval chains.
- Editing proposals in the review interface and revision loops.
- Parallel approval branches.
- Shared-deployment authentication and role-based authorization implementation; required before making the application available to other users.
- PostgreSQL migration and multiple workers.
- Real order systems, customer messaging, refunds, or payments.
- Arbitrary uploaded script execution or automatic insertion of checkpoints into unmodified scripts.
- Optional DeepSeek use inside the standalone script demonstration.
