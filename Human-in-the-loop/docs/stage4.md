# Stage 4: Ordinary script approvals

Stage 4 reuses the Stage 2 approval service without importing LangChain or
LangGraph into the script runners.

## Approval before launch

`ScriptLaunchRunner` registers a fixed local invocation with its script path,
content hash, exact arguments, and environment context. The runner launches
only the saved invocation after approval and validates the hash, path,
arguments, and context again immediately before execution. A changed
invocation raises `ProposalMismatch` and requires a new approval. Repeated
execution calls return the saved continuation result instead of launching a
second process.

The fixed demonstration script is
`examples/script_launch/fixed_demo.py`. It has no access to customer systems.

## Checkpoints inside a cooperating script

`ScriptCheckpointRunner` persists the current step, completed steps, inputs,
and outputs in `script_progress`. It pauses before mock lookup and before
simulated delivery using the same approval records and review screen as the
framework workflow. Recreate the runner with the same database after a
restart and call `resume(workflow_id)` to continue from the saved step.

An unmodified arbitrary script cannot reliably pause at internal lines.
Pre-launch approval controls the complete invocation; internal approvals
require explicit, resumable steps like the checkpoint runner.

Both demonstrations use mock data and work without a DeepSeek API key.
