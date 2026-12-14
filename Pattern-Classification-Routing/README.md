# Classification → Routing → Agents → Tools

A small Python example using a provider-neutral `LLMClient` with LangChain chat models.
One classifier identifies all requested
intents and returns safety fields. Ordinary `if/elif` conditions select focused agents. Each
agent calls its own read-only tool, which returns synthetic data from Python fixtures.

`main.py → classifier → safety/outcome check → if/elif router → agent → mock tool → answer`

| Classification intent | Selected agent | Its only tool | Example |
| --- | --- | --- | --- |
| `order_status` | `OrderAgent` | `get_order` | Where is ORD-1001? |
| `product_info` | `ProductAgent` | `get_product` | Tell me about PROD-001. |
| `support_policy` | `SupportAgent` | `get_support_policy` | What is your return policy? |

Multiple intents run sequentially. For example, asking about an order, a product, and returns
selects all three agents. Repeated intents remain separate tasks.

## Run

Use Python 3.12+ and uv from this project directory:

```powershell
uv sync --locked
uv run python main.py --help
```

Set `LLM_API_KEY` in the environment or a root `.env` based on [.env.example](.env.example).
Keep secret values outside source control.

```powershell
uv run python main.py "Where is order ORD-1001?"
uv run python main.py "Tell me about PROD-001 and explain the return policy."
uv run python main.py "Where is ORD-1001, what is PROD-001, and what is your shipping policy?"
```

The script prints one JSON object containing `classification`, `results`, and any controlled
`error`. Each result shows its `intent`, `agent`, `tools` (arguments and mock results), and
`answer`, so the complete route is visible.

Exit codes: `0` completed/clarification/unsupported/help; `1` execution/configuration failure;
`2` invalid input; `3` policy block. Earlier completed answers remain if a later agent fails;
all subsequent tasks stop.

## Read the flow

1. [main.py](main.py) loads settings and runs one request.
2. [workflow.py](src/routing_classification/workflow.py) classifies once, checks the decision,
   and processes its task list.
3. [classification.py](src/routing_classification/classification.py) describes the supported
   intents and safety policy. Its strict JSON includes `is_safe` and `policy_violation`.
4. [router.py](src/routing_classification/router.py) selects an agent with three explicit
   `if/elif` conditions.
5. [agents/base.py](src/routing_classification/agents/base.py) runs the short tool-calling loop.
   Each agent supplies one tool and its own instructions.
6. [tools/mock_data.py](src/routing_classification/tools/mock_data.py) contains all business data.

A policy block stops before routing. Missing or contradictory safety fields fail closed.
Guardrails are local checks; there is no separate guardrail model call.

Agents use LangChain `bind_tools` and real model-generated tool calls. The tools themselves use
mock data and need no network, database, embeddings, or API server. RAG and LiteLLM are absent
from the active implementation. There is no LangGraph dependency.

The simplified showcase covers orders, products, and support policies. Generic text actions,
cross-task output dependencies, configurable model-routing registries, and the earlier sample
HTTP server have been replaced. The previous implementation and historical evaluations are
preserved in ignored `artifacts/before-simplification/`.

## Model integration

The application uses [LLMClient](src/routing_classification/integrations/llm.py) and generic
`LLM_API_KEY`, `LLM_MODEL`, `LLM_BASE_URL`, and `LLM_TIMEOUT_SECONDS` settings.
The default provider is created in one small `create_chat_model` factory. To use another
LangChain chat model, pass `LLMClient(settings, chat_model=your_chat_model)`; routing,
classification, and agent/tool code stay the same. The model must support JSON-object output
and tool calling. See [configuration](docs/configuration.md) for the current default adapter.

## Verify

Default checks require no LLM credentials or provider calls:

```powershell
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run pyright
```

Optional live check:

```powershell
uv run python scripts/smoke.py
```

The live check verifies a three-intent request and reports agents, tools, and actual model-call
count. A normal run uses seven calls: one classifier, then a tool-selection turn and an answer
turn for each of three agents. It makes no separate guardrail call.

See [the plan](docs/plan.md), [completed checklist](docs/todo.md),
[architecture](docs/architecture.md), [configuration](docs/configuration.md),
[project structure](docs/STRUCTURE.md), and [verification record](docs/verification.md).

