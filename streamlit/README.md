# Streamlit Mastery Project: AI Support Review Workspace

A Streamlit app for learning a real support review workflow. It loads fictional tickets, generates a proposed reply with a bounded agent, and requires a human to approve or reject it. Approved replies are marked **ready to send**; the app never sends a customer message.

See the [project plan](docs/PROJECT_PLAN.md) and [development checklist](docs/todo.md).

## Run locally

Python 3.12 and [uv](https://docs.astral.sh/uv/) are recommended.

```powershell
uv sync --extra dev
uv run --env-file .env streamlit run streamlit_app.py
```

Open the local URL printed by Streamlit. The app creates `support_review.db` and loads fictional data on first run. On the Review page, **Offline example** works without an API key and makes no LLM requests.

The same uv commands work on macOS and Linux.

## Use DeepSeek

Open the ignored `.env` file and add your key after `DEEPSEEK_API_KEY=`. The `uv run --env-file .env` command loads it for the app. `.env.example` is a safe template; keep your actual key only in `.env`. You can also use your shell environment or `.streamlit/secrets.toml`. Do not add the key to source control or paste it into chat. The endpoint and model can be changed with `DEEPSEEK_ENDPOINT` and `DEEPSEEK_MODEL`. The default model is `deepseek-chat`.

DeepSeek calls may incur API charges. Routine automated tests make no live requests. The development verification budget of **two API requests total** has been used for one successful live proposal check. No further live test calls are planned under that budget. Normal use of the DeepSeek mode makes API requests when you generate proposals.

## Review workflow

1. Find a fictional ticket in **Inbox**.
2. Open **Review**, generate a proposal, and inspect its reason and cited articles.
3. Edit the reply or priority, enter a reviewer label, then approve or reject.
4. Inspect the decision and earlier proposal versions in **Audit**; download a CSV if needed.

The reviewer label is for the audit trail; this learning version has no authentication. Use only fictional data. Authentication and authorization are required before using this app with real support data or multiple reviewers.

For deployment, set `streamlit_app.py` as the entry point, configure `DEEPSEEK_API_KEY` in the host's secrets or environment settings, and provide durable storage for the SQLite file. A temporary deployment filesystem will lose reviews after a restart.

## Reset sample data

Stop the app and delete the local `support_review.db` file. The next run recreates it from `data/sample_tickets.json` and `data/sample_kb.json`. To store the database elsewhere, set `APP_DATABASE_PATH` to a writable path before starting the app.

## Tests

```powershell
uv run --extra dev --env-file .env python -m pytest -q
```

The tests use fake DeepSeek responses. They do not need a key or make network requests.

## Structure

```text
streamlit_app.py       Streamlit entry point and navigation
app/pages/             Inbox, Review, and Audit views
app/support_agent.py   Read-only tools and bounded agent loop
app/deepseek_client.py DeepSeek API boundary
app/repository.py      SQLite schema and operations
app/models.py          Proposal types and errors
app/config.py          Configuration and secrets
app/report.py          Cached audit reporting
pyproject.toml         uv project and dependencies
.env.example           API key template; .env is ignored
data/                  Fictional seed data
tests/                 Offline tests
docs/                  Plan and staged checklist
```
