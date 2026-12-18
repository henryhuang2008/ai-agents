# Stage 2: Shared approval service

Stage 2 provides one framework-independent approval contract for support
workflows and cooperating scripts. Application-owned records are stored in
SQLite and do not import LangChain, LangGraph, or script-runner decision
formats.

## Local startup

Copy `.env.example` to `.env`, then start the terminal workflow:

```text
python -m hitl.main support "Check the status of order ORDER-123 and draft a reply."
```

The server creates the SQLite schema on startup. Set `DATABASE_URL` to a
different `sqlite:///...` path to use a separate local demonstration database.
The default review identity is `local-reviewer`; this is suitable only for the
private local MVP. Authentication and authorization are required before shared
deployment.

## Terminal operations

- `python -m hitl.main list` lists pending approvals.
- `python -m hitl.main review <approval-id>` approves or rejects a proposal.
- `python -m hitl.main status <workflow-id>` prints workflow status.
- `python -m hitl.main recovery` prints recovery state.

Approval decisions are limited to `approved` and `rejected`; stored approval
statuses are `pending`, `approved`, and `rejected`. Workflow status is tracked
separately. An approved decision creates exactly one durable continuation.
Continuation claiming validates the proposal version and canonical payload
hash before execution.

## Using the terminal

Include an order ID such as `ORDER-123`. The script pauses for approval before
lookup and again before simulated delivery. Approving or rejecting each
checkpoint advances the workflow and prints the final result.

The workflow requires `DEEPSEEK_API_KEY`. The terminal review prompt displays
the exact payload and proposed reply. No real order system or messaging service is
connected.
