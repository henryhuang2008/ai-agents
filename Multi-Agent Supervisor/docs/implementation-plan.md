# Implementation Plan Reference

Updated: 2026-12-17.

Implementation has resumed after the earlier project reset. `main.py` now runs the supervisor and its three specialist subagents on a synthetic case, followed by deterministic policy evaluation. Persistent Human-in-the-Loop and execution integration remain pending.

The revised planning documents are:

- [PLAN.md](PLAN.md): scope, technology choices, Human-in-the-Loop, architecture decisions, and acceptance criteria.
- [TODO.md](TODO.md): staged tasks and verified completion status.
- [architecture.md](architecture.md): proposed component boundaries and execution flow.

DeepSeek uses LangChain's `langchain-deepseek` integration with `ChatDeepSeek`. See [integration evidence](INTEGRATION.md) for the live reference-case result and current limitations.
