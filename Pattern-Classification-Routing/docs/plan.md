# Classification and routing — simplified plan

Status: implemented and verified. See [the completed checklist](todo.md) and [verification](verification.md).

Approved direction: simplify the existing application to explicit conditional routing, mock-data
tools, and a provider-neutral LangChain LLM client. This replaces the previous LiteLLM/task-graph design.

## Flow

`main.py → classify once → check safety/outcome → if/elif route → selected agent → mock tool → answer`

The classifier produces strict JSON with `is_safe`, `policy_violation`, `outcome`, and an ordered
list of `{intent, query}` tasks. A single request may contain multiple intents. Tasks execute
sequentially in that order; there is no dependency planner or output-reference language.

| Intent | Condition in router | Agent | Allowed tool | Example |
| --- | --- | --- | --- | --- |
| order_status | intent == "order_status" | OrderAgent | get_order | Where is ORD-1001? |
| product_info | intent == "product_info" | ProductAgent | get_product | Tell me about PROD-001. |
| support_policy | intent == "support_policy" | SupportAgent | get_support_policy | What is the return policy? |

Agents use the configured chat model's `bind_tools` to choose and call their own tool, then answer using its result.
A short bounded Python loop processes LangChain tool-call messages. Tool names and arguments
are validated locally. Mock data is synthetic and stored in Python; order access uses a fixed
demo-customer scope. It is not production authentication. All tools are read-only.

## Decisions

- Keep the direct `uv run python main.py "<request>"` entry point and JSON output.
- Use `LLMClient` for classification and agent model calls; isolate the default provider factory.
- Remove LiteLLM, provider/model routing aliases, YAML routes, and the HTTP sample server.
- No RAG, retrieval, embeddings, vector database, LangGraph, HTTP application, or external tools.
- Preserve multi-intent classification and guardrail short-circuiting in the same classifier call.
- Unknown/malformed safety decisions fail closed. Unsupported or ambiguous requests run no agents.
- Validate the whole task list before dispatch. Agent/tool failure stops later tasks; completed
  answers remain. Limit task count, agent turns, and tool calls; use finite provider timeouts.
- Replace the original summarization/translation showcase with the three concrete tool-agent
  examples above. Cross-task dependencies and generic text actions are outside this simpler demo.
- Use generic `LLM_*` environment/root `.env` configuration; never print keys or raw exceptions.
- Preserve the prior implementation in an ignored local backup before replacing active files.
  Historical evaluation results do not measure this new design.

## Structure

```text
main.py
pyproject.toml / uv.lock
src/routing_classification/
  core/config.py, schemas.py
  integrations/llm.py
  classification.py
  router.py
  workflow.py
  agents/base.py, order.py, product.py, support.py
  tools/mock_data.py, orders.py, products.py, support.py
tests/                       # Offline classifier, routing, tool, agent, workflow, script checks
scripts/smoke.py              # Optional live LLM check
docs/plan.md, todo.md, STRUCTURE.md, architecture.md, verification.md
README.md / .env.example
```

## Acceptance

One multi-intent request visibly routes to different agents and their allowlisted mock tools.
Blocked input invokes no agent/tool. Offline tests, Ruff, Pyright, and lock checks pass.
Run live verification if configured credentials are available; otherwise report it as unrun.

## Provider-neutral naming update

Use LLMClient in integrations/llm.py and generic LLM_API_KEY, LLM_MODEL, LLM_BASE_URL,
and LLM_TIMEOUT_SECONDS settings. Keep provider details inside the default model factory.
Accept an injected LangChain chat model so another provider can be used without changing
classification, routing, agents, or tools. The selected provider's SDK and actual model/URL
values retain their real identifiers. Preserve existing environment settings as compatibility
aliases, update docs/imports/tests, and verify the current behavior offline.