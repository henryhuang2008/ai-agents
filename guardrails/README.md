# Guardrails Agent

A planned Python learning project for building and evaluating a reliable, guarded agent with DeepSeek, LiteLLM Proxy, LangGraph, and LangChain.

**Current status: documentation only.** No application code, dependency configuration, credentials, or runtime integrations have been created.

## Agreed constraints

- Use DeepSeek as the LLM provider.
- Use LiteLLM Proxy as the required model gateway from the first live model integration.
- Use Python and uv for development, dependencies, and execution.
- Use a root Python script, `main.py`, as the eventual entry point.
- Plan before implementation; do not write application code in this phase.

The intended application command after implementation is `uv run python main.py`. LiteLLM Proxy is a separate local service that must be ready before live mode starts; its startup will also use uv-managed dependencies. Neither path is runnable yet.

The required live model path is `main.py -> LangGraph/LangChain -> LiteLLM Proxy -> DeepSeek`. The application uses a LangChain OpenAI-compatible client configured for the gateway, while the gateway owns the upstream DeepSeek credential. All application model calls, including repairs, optional judges, and live evaluations, follow this path; offline tests use fakes. Direct application-to-DeepSeek calls are outside the design.

## Learning scenario

Build a customer-support agent that reads synthetic customer orders and approved policies, answers questions with evidence, drafts emails, and proposes simulated refunds. Use customer, support-agent, and supervisor identities to exercise access control and approval workflows. No real payments or outbound email are included in the initial scope.

## Planning documents

- [Implementation plan](docs/plan.md): scope, stack, stages, and completion gates.
- [Architecture](docs/architecture.md): trust boundaries, graph flow, enforcement, and failure behavior.
- [LiteLLM integration](docs/litellm.md): required gateway topology, credentials, guardrail boundaries, and operational gates.
- [Project structure](docs/project-structure.md): proposed files, directories, and ownership.
- [Detailed tasks](todo.md): staged implementation checklist and acceptance criteria.

## Working principles

Enforce authorization and business rules outside the model. Treat model-generated actions as proposals. Check untrusted content before use, validate actions before execution, and validate responses before release. Evaluate legitimate task completion alongside attack resistance.
