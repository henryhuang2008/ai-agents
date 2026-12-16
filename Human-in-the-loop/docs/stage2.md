# Stage 2: Shared approval service

Stage 2 provides one framework-independent approval contract for support
workflows and cooperating scripts. Application-owned records are stored in
SQLite and do not import LangChain, LangGraph, or script-runner decision
formats.

## Local startup

Copy `.env.example` to `.env`, then initialize and start the review server:

```text
uvicorn hitl.app.api.main:app --reload
```

The server creates the SQLite schema on startup. Set `DATABASE_URL` to a
different `sqlite:///...` path to use a separate local demonstration database.
The default review identity is `local-reviewer`; this is suitable only for the
private local MVP. Authentication and authorization are required before shared
deployment.

## API contract

- `POST /workflows` starts a workflow record.
- `GET /workflows/{workflow_id}` returns status, phase, request, and outcome.
- `GET /workflows/{workflow_id}/audit` returns decision and execution history.
- `POST /approvals` saves a pending proposal.
- `GET /approvals?status=pending` lists review items.
- `GET /approvals/{approval_id}` inspects the exact action payload.
- `POST /approvals/{approval_id}/decision` accepts JSON or the browser form.

Approval decisions are limited to `approved` and `rejected`; stored approval
statuses are `pending`, `approved`, and `rejected`. Workflow status is tracked
separately. An approved decision creates exactly one durable continuation.
Continuation claiming validates the proposal version and canonical payload
hash before execution.

## Using the local page

Open `/` and enter an order-support request:

Click **Start order support** to start the LangChain/LangGraph workflow. Include
an order ID such as `ORDER-123`. The page pauses for approval before lookup and
again before simulated delivery. Approving or rejecting each checkpoint
advances the workflow and opens the next review or result page.

The workflow requires `DEEPSEEK_API_KEY`. The browser review screen lists
pending requests and links to their detail pages. Payloads and proposed replies
are rendered as escaped text. No real order system or messaging service is
connected.
