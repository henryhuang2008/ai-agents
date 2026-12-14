# LiteLLM Integration Checklist

See the [integration plan](litellm-integration-plan.md) and [code structure](STRUCTURE.md).

## Stage 1 — Define the use case

- [x] Use one rough email draft as input and return one polished version for review.
- [x] Select providers from YAML. Keep DeepSeek and Groq as an editable example.

## Stage 2 — Configure LiteLLM

- [x] Set up the local Python project with `uv` and add the dependencies listed in the plan.
- [x] Define the example deployments, the `rewrite-email` alias, and the fallback map in `config.yaml`, along with the timeout and retry limit.
- [x] Read configured API key references from the environment and initialize one LiteLLM Router. Allow models that need no API key.

## Stage 3 — Connect the workflow

- [x] Read the editable `DRAFT` constant in `main.py` and print the result.
- [x] Mask email addresses and phone numbers with Python `re` before building the LangChain prompt.
- [x] Ask the model to improve the wording in the original language and preserve the meaning and placeholders.
- [x] Report an unavailable result for provider failure or empty output. Log model, timing, fallback, token counts, and estimated completion cost when available.

## Stage 4 — Check the complete flow

- [x] Run one draft through the default path and check the revised text, logged token counts, and cost estimate when available.
- [x] Use placeholder test contacts to verify masking before the model call.
- [x] Simulate a primary timeout and verify that the configured backup receives the same redacted input.
- [x] Verify that optional response caching reuses an identical redacted request and skips a second provider call when enabled.

Initial verification used a live DeepSeek request, which reported 102 input tokens, 137 output tokens, and an estimated $0.0000975. Controlled HTTP checks now cover YAML-defined aliases, Groq and OpenAI fallbacks, a missing fallback key, a keyless local Ollama model, and caching enabled and disabled. The suite has 17 passing tests.
