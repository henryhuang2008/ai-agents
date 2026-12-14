# LiteLLM Integration Plan

## Use case

Rewrite a rough email draft into a clear, polite version. Set `DRAFT` near the top of `main.py`, run the script, and review the revised text. The rewrite keeps the original meaning and language.

## Technology stack

| Technology | Role in the app |
| --- | --- |
| Python 3.12+ and `uv` | Run the script and manage dependencies. |
| LangChain Core (`langchain-core`) | Build the email rewrite prompt and pass it to LiteLLM. |
| LiteLLM (`litellm`) | Route calls inside the Python process and handle retries, fallback, and optional response caching. |
| LiteLLM supported chat models | Select the providers in `config.yaml`. The checked-in example uses DeepSeek with Groq as the backup. |
| PyYAML (`pyyaml`) | Load `config.yaml` at startup. |
| Python `re` | Mask email addresses and phone numbers locally. |
| Python `logging` and `pytest` | Record request metadata and run focused checks. |

## Request flow

**Email draft → local redaction → LangChain → LiteLLM Router → revised draft**

1. The script checks that the draft is nonempty and replaces matching email addresses and phone numbers with `[EMAIL]` and `[PHONE]`.
2. LangChain asks for a polished version in the original language. The prompt tells the model to preserve facts and leave placeholders intact.
3. LiteLLM calls the chat model assigned to `rewrite-email`. The Router can retry or switch to a configured backup using the same redacted draft.
4. The script prints the revised email for review or reports that the rewrite is unavailable. The user can fill in placeholders when copying the result.

## Configuration

- In `config.yaml`, `alias` selects the starting model group, `model_list` defines the deployments, and `router_settings.fallbacks` sets the fallback order. Timeout, retry limits, and redaction rules also live in the file.
- To change providers, set `litellm_params.model` to the chat model ID LiteLLM expects, then add any provider settings it requires. For example, use `openai/<model-id>` with `api_key: os.environ/OPENAI_API_KEY` for OpenAI. A local endpoint can supply `api_base` and omit `api_key` if it needs no key.
- API key values come from the environment. If a configured backup key is missing, the script runs with the primary. For a single model, keep one deployment and omit the fallback map. Keep draft and reply text out of logs.
- Log which model answered, elapsed time, and whether fallback happened. Stop before the model call if local redaction errors.
- Log input and output token counts when the provider reports them. Use LiteLLM to estimate the cost of the responding model's completion when usage and pricing are available. Leave the estimate unavailable when either is missing.

## Reuse response caching

Set `cache_responses: true` inside the existing `router_settings` section of `config.yaml` to enable LiteLLM's in-memory cache with the supplied configuration. The checked-in setting is `false`.

The Router can reuse a response when the model group and redacted request match. Logs show `cache_hit=True` and zero estimated cost for the reused completion. For another app, create the Router once and reuse it for multiple requests. The email script handles one draft per run, so each run starts with an empty cache.

## Run locally

Run `uv sync`, then `uv run python main.py`. With keys in a local `.env` file, run `uv run --env-file .env python main.py` instead. The checked-in example uses `DEEPSEEK_API_KEY` for the primary and `GROQ_API_KEY` for the fallback.

Edit `DRAFT` near the top of `main.py` before running it. The script prints the rewrite to standard output and sends status and metadata to standard error.

## What counts as working

- One rough draft produces a revised email.
- Email addresses and phone numbers covered by the rules are masked before either provider sees the draft.
- A simulated primary timeout switches to the configured backup using the same redacted input.
- The script reports an unavailable result if no configured route succeeds.

See [todo.md](todo.md) for the build steps and [STRUCTURE.md](STRUCTURE.md) for the proposed code layout.

## Reference

The notebook demonstrates LiteLLM routing, provider fallback, and LangChain integration. [LLM Gateway tutorial notebook](https://github.com/krishnaik06/Langchain-V1-Crash-Course/blob/main/llm_gateway_tutorial.ipynb)
