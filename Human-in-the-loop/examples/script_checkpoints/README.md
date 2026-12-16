# Cooperating script checkpoint example

The implementation is `hitl.features.scripts.checkpoints.ScriptCheckpointRunner`.
It saves each completed step and requires approval before mock lookup and before
simulated delivery. Recreate the runner with the same SQLite database after a
restart and call `resume(workflow_id)`; completed steps are not repeated.
