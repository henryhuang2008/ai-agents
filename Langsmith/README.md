# LangSmith support assistant

This project is a staged Python learning application for DeepSeek, Bailian, LangSmith tracing,
evaluation, tools, and monitoring. It currently implements the Stage 1 foundation.

## Setup

Use Python 3.12 and [uv](https://docs.astral.sh/uv/).

```powershell
uv sync
```

Copy `.env.example` to `.env` and replace placeholders locally. Never commit `.env`.

## Run the Stage 1 entry point

```powershell
uv run main.py "Why was I charged?" --session-id session-123 --user-id user-opaque-456
```

This stage does not make provider calls. Validate provider settings without a call:

```powershell
uv run main.py "test" --session-id session-123 --user-id user-opaque-456 --check-deepseek
uv run main.py "test" --session-id session-123 --user-id user-opaque-456 --check-bailian
```

## Environment routing

`APP_ENV` accepts `development`, `test`, or `production`. Matching LangSmith projects are
`support-development`, `support-test`, and `support-production`. An explicit
`LANGSMITH_PROJECT` that does not match the active environment is rejected.

## Tests

```powershell
uv run pytest -q
```

## Stage 2-7 local operations

```powershell
uv run scripts/build_index.py
uv run scripts/run_evaluation.py
uv run scripts/synthetic_traffic.py
uv run scripts/langsmith_dataset.py
uv run scripts/run_experiment.py
```

The LangSmith scripts require `LANGSMITH_API_KEY`. Live provider integration tests run only
when their credentials are configured.
