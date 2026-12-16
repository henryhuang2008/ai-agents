# Operational Runbook

## Setup

```powershell
uv sync
Copy-Item .env.example .env
```

Do not place credentials in `.env.example` or source files.

The application does not automatically load `.env`. For live mode set the key in
the application process environment:

```powershell
$env:DEEPSEEK_API_KEY = "<your-key>"
```

No LiteLLM Proxy process or gateway URL is required.

## Run

```powershell
uv run python main.py --scenario policy
```

Live startup fails if `DEEPSEEK_API_KEY` is missing. Live requests use the LiteLLM
Python SDK to call DeepSeek and may incur provider charges.

## Incident checks

- Check the DeepSeek provider status and application credential.
- Search `runtime/audit.jsonl` for the request ID.
- For a write, reconcile `runtime/state.sqlite3` by proposal ID before retry.
- Rotate the DeepSeek credential and test a known synthetic request.
- Disable write tools or the live provider route before changing policy or prompts.

## Safety

The project is synthetic only. It must not be used with real customer records or external actions without a separate production review.
