# Simplification TODO

Design: [plan.md](plan.md). Status: implemented and verified; see [verification.md](verification.md).

- [x] Preserve the previous implementation in an ignored local backup.
- [x] Replace LiteLLM/configured registries/task graphs with a provider-neutral LangChain LLM client.
- [x] Implement one joint safety + multi-intent classifier with strict output validation.
- [x] Implement explicit `if/elif` routes to OrderAgent, ProductAgent, and SupportAgent.
- [x] Add synthetic order, product, and support-policy tools with validated arguments.
- [x] Add a small bounded tool-calling loop; reject unknown tools and stop on failures.
- [x] Wire `main.py` and show classification, selected agents, tool results, and answers in JSON.
- [x] Verify multi-intent, policy blocks, invalid classification, tool isolation, scope,
      missing records, loop limits, partial failure, and script errors offline.
- [x] Run Ruff, Pyright, pytest, and the uv lock check.
- [x] Run a live smoke if credentials are available and record its actual status.
- [x] Synchronize README, architecture, configuration guidance, and project structure.

## Provider-neutral names

- [x] Rename the integration and application-facing class to llm.py / LLMClient.
- [x] Use generic LLM settings, keep existing configuration working, and allow chat-model injection.
- [x] Update imports, tests, errors, examples, project structure, and verification documentation.
- [x] Run pytest, Ruff, Pyright, and lock checks for the renamed implementation.