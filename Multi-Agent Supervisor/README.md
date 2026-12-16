# Multi-Agent Supervisor

A Python 3.12 project for a bounded, evidence-backed retail case supervisor.
The initial implementation uses synthetic records and simulated actions.

## Setup

Install [uv](https://docs.astral.sh/uv/) and run:

```powershell
uv sync
uv run python main.py
```

The app starts without provider credentials. Copy `.env.example` to `.env` and
set `DEEPSEEK_API_KEY` only when intentionally running a live provider check:

```powershell
Copy-Item .env.example .env
```

Live checks are separate from offline tests and may make billable provider
requests:

```powershell
uv run python scripts/live_smoke.py
```

Run offline checks with `uv run pytest`. See [docs/INTEGRATION.md](docs/INTEGRATION.md)
for current integration evidence and limitations, and [docs/POLICY.md](docs/POLICY.md)
for the initial synthetic authorization rules.