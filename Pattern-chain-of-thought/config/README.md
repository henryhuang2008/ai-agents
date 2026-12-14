# Configuration

Credentials belong in .env; experiment design belongs in JSON profiles.

| File | Purpose |
| --- | --- |
| ../.env | Local credentials, provider/profile selection, and spending controls |
| ../.env.example | Credential-free template |
| deepseek-staged.json | Default four-stage DeepSeek workflow |
| experiment.json | Original completed DeepSeek baseline |

Use LLM_PROVIDER=deepseek and EXPERIMENT_CONFIG=config/deepseek-staged.json.
Set DEEPSEEK_API_KEY locally, DEEPSEEK_BASE_URL=https://api.deepseek.com,
DEEPSEEK_MODEL=deepseek-flash, and DEEPSEEK_THINKING=disabled.
Existing credentials for supported providers are preserved.

OpenAI is optional: set LLM_PROVIDER=openai, the OPENAI_* values, and an
explicit matching profile with verified model-specific pricing. Process
environment variables override .env. There is no automatic provider fallback.

Existing paid-call and budget settings are retained. The runner enforces the
lower of the local budget and profile authorization. Keep results/budget.json:
removing a provider does not reset past spending.

Run uv run python run_project.py for a question, uv run python prepare_data.py
for data preparation, and uv run --extra dev pytest -q for offline tests.
See [getting started](../docs/getting-started.md).
