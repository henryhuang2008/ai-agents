# Multi-Agent Supervisor

A Python 3.12 project for a bounded, evidence-backed retail case supervisor.
The initial implementation uses synthetic records and simulated actions.

## Setup

Install [uv](https://docs.astral.sh/uv/) and run:

```powershell
uv sync
uv run python main.py
```

`main.py` runs a synthetic missing-delivery case through the actual supervisor
and its support, logistics, and payments subagents. All agents use LangChain's
`ChatDeepSeek`. Startup requires `DEEPSEEK_API_KEY` and makes live model requests.

For a new setup, copy `.env.example` to `.env` and set `DEEPSEEK_API_KEY`. Keep
an existing configured `.env` file:

```powershell
Copy-Item .env.example .env
```

Run `uv run python main.py` after configuring the key. The call path is:

```text
main.py -> run_case() -> run_supervisor()
                          +-- ask_support()   -> run_specialist(support)
                          +-- ask_logistics() -> run_specialist(logistics)
                          +-- ask_payments()  -> run_specialist(payments)
        <- specialist findings, validated proposal, and deterministic policy decision
```

The model chooses its delegation calls; specialist sessions run sequentially and
use scoped read-only business tools. The script prints progress, findings,
the supervisor's recommendation, and the policy outcome. Edit the reference
case in `adapters/fixtures.py`, or call `run_case()` with a validated `CaseRequest`
from Python to use another authorized synthetic case.

This stage stops after investigation and policy evaluation. It does not execute
refunds or replacements. Persistent human review and resumption remain Stage 4
work; the returned state indicates when review or escalation is needed.

Standalone integration diagnostics are available only through the separate
script and are not part of application startup:

```powershell
uv run python scripts/live_smoke.py
```

Case-wide and per-agent call budgets and a case deadline are configurable in
`.env.example`. Application middleware owns retries for HTTP 429 and 5xx errors
and counts attempts against the budgets; other failures end the investigation.
Independent provider SDK retries are disabled for case execution. Model requests
use the smaller of the request timeout and remaining case time.

Run offline checks with `uv run pytest`. See [docs/INTEGRATION.md](docs/INTEGRATION.md)
for current integration evidence and limitations, and [docs/POLICY.md](docs/POLICY.md)
for the initial synthetic authorization rules.
