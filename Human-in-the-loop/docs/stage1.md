# Stage 1: DeepSeek and project foundation

## Supported environment

Stage 1 targets Python 3.11 through 3.13. The pinned integration uses FastAPI
0.115.6, LangChain 0.3.25, LangChain OpenAI 0.3.16, LangGraph 0.3.34,
LangGraph SQLite checkpointing 2.0.6, Pydantic Settings 2.9.1, and Uvicorn
0.34.2. Development checks use pytest 8.3.5, pytest-asyncio 0.26.0, and Ruff
0.11.5.

DeepSeek is accessed through its OpenAI-compatible endpoint using
`langchain-openai`. The default `deepseek-chat` model is selected because it
supports the tool-calling exchange needed by the planned workflow. Model
availability and tool-call behavior should still be rechecked when changing
the provider configuration.

## Configuration

Copy `.env.example` to `.env` and set `DEEPSEEK_API_KEY`. The example also
defines the endpoint, model, SQLite location, timeout, retry limit, reviewer
identity, and request/tool budgets. `.env`, databases, and runtime logs are
ignored by Git. Never place a real key in source files, fixtures, logs, or
workflow payloads.

## Mock data and demonstration input

The fixture at `mock_data/orders/orders.json` contains shipped and delivered
orders. `ORDER-UNKNOWN` exercises the missing-order path and `ORDER-FAIL`
causes a deterministic simulated lookup failure without contacting a real
order system.

The Stage 1 demonstration input is:

> Check the status of order ORDER-123 and prepare a reply.

## Validation

Install the project and development dependencies, then run:

```text
python -m pytest
python examples/stage1_validate.py
```

The first command is offline. The second requires a valid key and performs a
plain response, one structured `lookup_order` proposal, and one response after
the mock tool result. The client enforces three provider requests and one tool
call for the run. Provider failures are raised to the caller without printing
the key or converting the failure into a successful-looking result.

No real order system or customer delivery service is connected in Stage 1.
