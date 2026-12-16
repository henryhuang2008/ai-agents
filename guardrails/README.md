# Guardrails Agent

A Python learning project for building and evaluating a guarded agent with DeepSeek, the LiteLLM Python SDK, and LangGraph.

**Current status:** The synthetic demo uses DeepSeek. A provider credential is required.

## Agreed constraints

- Use DeepSeek as the LLM provider.
- Use the LiteLLM Python SDK for model calls; no proxy or gateway URL is required.
- Use Python and uv for development, dependencies, and execution.
- Use a root Python script, `main.py`, as the entry point.

Set `DEEPSEEK_API_KEY` in the application environment, then run
`uv run python main.py`. The path is `main.py -> LangGraph -> LiteLLM SDK -> DeepSeek`.
The SDK runs in-process, so proxy-specific guardrails, authentication, and accounting do not apply.

## Learning scenario

Build a customer-support agent that reads synthetic customer orders and approved policies, answers questions with evidence, drafts emails, and proposes simulated refunds. Use customer, support-agent, and supervisor identities to exercise access control and approval workflows. No real payments or outbound email are included in the initial scope.

## Planning documents

- [Implementation plan](docs/plan.md): original scope and completion gates.
- [Architecture](docs/architecture.md): original trust boundaries and graph design.
- [LiteLLM integration](docs/litellm.md): original proxy design, superseded by the SDK.
- [Project structure](docs/project-structure.md): proposed files, directories, and ownership.
- [Detailed tasks](todo.md): staged implementation checklist and acceptance criteria.

## Working principles

Enforce authorization and business rules outside the model. Treat model-generated actions as proposals. Check untrusted content before use, validate actions before execution, and validate responses before release. Evaluate legitimate task completion alongside attack resistance.
