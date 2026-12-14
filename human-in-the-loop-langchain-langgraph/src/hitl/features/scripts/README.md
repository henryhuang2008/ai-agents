# Ordinary script execution

Owns script runner coordination, saved step progress, and continuation after human review. This feature must operate without LangChain, LangGraph, or a DeepSeek API key.

| Folder | Function |
| --- | --- |
| `launch/` | Register a script, save its exact version and arguments, request approval, and launch the matching approved invocation. |
| `checkpoints/` | Pause a cooperating script at explicit steps, persist outputs, and resume the next approved step. |

Use the shared approval service and persistence interfaces. Example script bodies belong under the repository's `examples/` directory, separate from reusable runner functionality.

Implementation starts in Stage 4 of the [checklist](../../../../docs/todo.md). No scripts or runner code exist yet.
