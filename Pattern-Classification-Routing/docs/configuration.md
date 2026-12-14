# Configuration

Settings come from process environment or root `.env`; process environment wins.
No YAML route/model files are needed. Never commit `.env`. Keys are excluded from settings
serialization, representation, and controlled errors.

| Variable | Default | Purpose |
| --- | --- | --- |
| `LLM_API_KEY` | unset | Required by the default adapter for live model calls |
| `LLM_MODEL` | `deepseek-chat` | Model identifier for the configured provider |
| `LLM_BASE_URL` | `https://api.deepseek.com` | Provider base URL |
| `LLM_TIMEOUT_SECONDS` | `30` | Finite timeout for each default-provider call |
| `MAX_TASKS` | `5` | Maximum executable tasks per request |
| `MAX_AGENT_TURNS` | `3` | Bounded model turns per agent |
| `MAX_INPUT_CHARS` | `10000` | Input length limit before classification |
| `MAX_ANSWER_CHARS` | `20000` | Per-agent answer release limit |

The application-facing integration is `LLMClient` in `integrations/llm.py`. Its small
`create_chat_model` factory currently constructs the installed `ChatDeepSeek` SDK adapter.
Provider-specific package names and real endpoint/model identifiers remain inside that setup;
classification, routing, agents, error messages, and public settings use generic LLM names.

To use another provider's configured LangChain chat model:

```python
from routing_classification.integrations.llm import LLMClient
from routing_classification.workflow import Application

# chat_model is an already configured LangChain chat model for your chosen provider.
client = LLMClient(settings, chat_model=chat_model)
application = Application(client, settings)
```

The injected chat model must support JSON-object output, `bind_tools`, and LangChain messages.
Configure its own credentials, finite timeout, token limits, and retries. Injected models bypass
the default adapter and its key requirement. Changing `LLM_BASE_URL` alone does not change the SDK
adapter. For a new command-line default, update only `create_chat_model`.

Existing `DEEPSEEK_API_KEY`, `DEEPSEEK_MODEL`, `DEEPSEEK_BASE_URL`, and
`DEEPSEEK_TIMEOUT_SECONDS` values are accepted as legacy aliases. Within the same configuration
source, canonical `LLM_*` names take priority. Process environment still overrides `.env`,
including when the environment uses a legacy alias. New configuration should use `LLM_*`.

The default model temperature is zero, output tokens are limited to 2,048 per turn, and provider
retries are zero. A model/tool failure stops later tasks. Endpoint credentials, queries, and
fragments are rejected; request text cannot select the model or endpoint.

Help, mock tools, and offline tests need no key. The live smoke exits with code `2` and a
`skipped` status if a key is absent.

Synthetic data lives in `tools/mock_data.py`:

- Accessible orders: `ORD-1001` (shipped), `ORD-1002` (processing).
- Inaccessible demo order: `ORD-2001`; returned as not found.
- Products: `PROD-001` (keyboard), `PROD-002` (notebook).
- Policy topics: `returns`, `shipping`, `warranty`.

The customer identity is a fixed application-owned demo constant. The classifier and tool
arguments cannot override it. This sample requires no real business-service credentials.
