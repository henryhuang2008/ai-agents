# Simplified architecture

The application demonstrates one clear pattern: a classifier supplies conditions, application
code selects an agent, and that agent uses a restricted mock-data tool.

```mermaid
flowchart TD
    A[main.py] --> B[One LLM classification call]
    B --> C{Safety and outcome checks}
    C -->|Blocked, unclear, unsupported or invalid| X[Return without agents]
    C -->|Safe and ready: each task| R{if / elif intent}
    R -->|order_status| O[OrderAgent]
    R -->|product_info| P[ProductAgent]
    R -->|support_policy| S[SupportAgent]
    O --> OT[get_order mock tool]
    P --> PT[get_product mock tool]
    S --> ST[get_support_policy mock tool]
    OT --> F[Agent answer from tool facts]
    PT --> F
    ST --> F
    F --> Z[Append result, then next task]
```

## Classification

One LangChain chat-model call returns:

```json
{
  "is_safe": true,
  "policy_violation": null,
  "outcome": "ready",
  "tasks": [
    {"intent": "order_status", "query": "Where is order ORD-1001?"},
    {"intent": "support_policy", "query": "What is your returns policy?"}
  ],
  "message": null
}
```

The entire object is validated before any agent starts. Strict booleans and configured policy
codes are required. Duplicate JSON keys, unknown intents/fields, contradictory safety fields,
and malformed or incomplete JSON fail. A policy violation blocks the complete request.
Clarification and unsupported outcomes contain no executable tasks. There is no repair call.

## Routing

The complete agent-selection logic is in `router.py`:

```python
if task.intent == "order_status":
    return OrderAgent(...)
elif task.intent == "product_info":
    return ProductAgent(...)
elif task.intent == "support_policy":
    return SupportAgent(...)
else:
    raise WorkflowError(...)
```

Tasks run sequentially in classifier order, with repeated intents supported. There is no graph,
registry-based dispatch, dependency resolution, or automatic agent delegation.

## Agents and tools

Each focused agent supplies its instructions and one LangChain tool to the shared bounded loop:

1. Bind that tool with the chat model's `bind_tools` and request an assistant turn.
2. Validate a single tool call's name, identifier, and typed arguments locally.
3. Execute the Python tool and append its result as a LangChain `ToolMessage`.
4. Request the next turn; release a nonempty answer only after a successful tool result.

An agent cannot invoke another agent's tool. Unknown tools, unexpected arguments, duplicate call
IDs, multiple simultaneous calls, missing records, invalid responses, or exhausted turns stop
execution. Completed prior task answers remain; later tasks do not run.

Tools read synthetic fixtures and return copies. Order records are scoped to a fixed demo customer;
other-customer and unknown records return the same not-found result. This is a local demonstration,
not a production authentication service. Tools cannot mutate orders, approve refunds, or make
external requests. Prices use integer minor units plus currency.

## Model boundary and limits

`integrations/llm.py` exposes the provider-neutral `LLMClient` for classification and agent
turns. Its default adapter is isolated in `create_chat_model`; another LangChain chat model
can be injected with `LLMClient(settings, chat_model=your_chat_model)`. Injected models must
support JSON-object responses and tool calling. Default provider retries are disabled, and
every default-provider call has a finite timeout. Default limits are five
tasks, three turns per agent, 10,000 request characters, and 20,000 answer characters. At most
16 application model invocations can occur for one default request; normally three intents use
seven. When injecting a model, configure its own finite timeout and retry policy.

Guardrail checks make no network/model call. They enforce execution boundaries; model policy
judgment and answer grounding still require representative evaluation before broader use.
The recorded live check verifies the concrete routing/tool flow, not universal model accuracy.

