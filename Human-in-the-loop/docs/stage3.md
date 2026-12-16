# Stage 3: LangChain and LangGraph workflow

The support demonstration uses one stable workflow ID and two sequential
approval checkpoints:

1. LangChain proposes the protected `lookup_order` tool call.
2. LangGraph pauses after drafting and before simulated delivery.

The LangChain agent factory pauses before its `tools` node, and the support
workflow records an explicit approval before calling `lookup_order`. The
workflow graph stores the exact action payload and uses the shared continuation
claim before executing either protected action.

## Durable resume

`SupportWorkflow` uses `langgraph-checkpoint-sqlite` with the same local SQLite
database family as the application records. The workflow thread ID is the
application workflow ID. `start()` returns when the first interrupt is
pending; `resume(workflow_id)` resumes the persisted graph after the matching
approval is decided. A restart can construct a new `SupportWorkflow` with the
same database paths and continue from either checkpoint.

Delivery is deliberately simulated and idempotent within the process. No real
customer messaging or order system is connected.

## Demonstration shape

Tests use a deterministic fake support agent, while the production path can use
`DeepSeekSupportAgent` with the Stage 1 DeepSeek client:

```python
workflow.start("Check order ORDER-123 and draft a reply.", "ORDER-123")
# review and approve the tool_lookup approval
workflow.resume(workflow_id)
# review and approve the response_review approval
workflow.resume(workflow_id)
```

Rejecting either approval changes the workflow to `rejected` and prevents the
lookup or delivery action at that checkpoint.
