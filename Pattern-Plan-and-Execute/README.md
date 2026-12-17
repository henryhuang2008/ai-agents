# Plan-and-Execute Research Agent

A Python research assistant that creates an explicit plan, executes its tasks, revises unfinished work when evidence changes the premise, and writes a brief with source citations. It uses **uv, ordinary Python, Pydantic, and the official OpenAI SDK**. DeepSeek is the default provider; OpenAI is optional. There is no LangGraph, LangChain, or gateway server.

## Why this is Plan-and-Execute

The planner generates task objectives, dependencies, expected outputs, and completion criteria for the actual question. The Python runner schedules those tasks from the stored plan. A research task can use several search/fetch/extract actions, while a comparison task can use dependency findings without calling a tool. Review usually advances the existing plan; a material contradiction can replace pending work or supersede an invalidated output and its dependents.

The application does not supply a universal research task sequence. Fixed and scripted plans exist only as explicitly labeled evaluation baselines and test fixtures. See [the design](docs/plan.md), [implementation checklist](docs/todo.md), and [actual project structure](docs/STRUCTURE.md).

## Setup and run

Use Python 3.12+ and [uv](https://docs.astral.sh/uv/):

```powershell
uv sync --locked
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
uv run python main.py
```

Set `DEEPSEEK_API_KEY` in your local `.env`. Edit `RESEARCH_REQUEST` in `main.py` to change the question, audience, constraints, or seed URLs. The default question compares hosted and self-hosted vector search for a small Python team. Importing `main.py` does not start a run. No command-line arguments or installed console command are used.

**Fixture source mode still makes real LLM requests.** It uses frozen synthetic documents for evidence; it does not replace the model. Run the offline evaluation below to exercise the runtime without provider requests.

Startup validates all selected role configurations before creating provider clients. Exit codes are `0` for a complete brief or a clarification, `1` for partial output/failure, `2` for configuration/startup failure, and `130` for an interrupted research run. A run that cannot finish keeps a partial brief and manifest when output storage is available.

## Agent code layout

- `agent/runner.py`: the `run_research` entry point and main loop. Helpers handle plan setup, task review and retries, revision feedback, progress, and finalization.
- `agent/roles/`: planner, executor, reviewer, replanner, and writer implementations.
- `agent/runtime/`: shared run state and execution limits.
- `agent/prompts.py`: the role instructions, kept together for comparison and editing.

See [the complete structure](docs/STRUCTURE.md) for the surrounding gateway, tools, and tests.

## Provider and role configuration

The gateway is an in-process Python adapter. Configure provider-specific keys and model IDs in `.env`; no `LLM_GATEWAY_BASE_URL` or shared gateway key is required.

```dotenv
LLM_DEFAULT_ROUTE=deepseek
LLM_DEEPSEEK_MODEL=deepseek-chat
DEEPSEEK_API_KEY=
OPENAI_API_KEY=
LLM_OPENAI_MODEL=

LLM_PLANNER_ROUTE=
LLM_PLANNER_MODEL=
LLM_EXECUTOR_ROUTE=
LLM_EXECUTOR_MODEL=
LLM_REVIEWER_ROUTE=
LLM_REVIEWER_MODEL=
LLM_WRITER_ROUTE=
LLM_WRITER_MODEL=
```

Blank role routes inherit `LLM_DEFAULT_ROUTE`. Blank role model IDs inherit the selected provider's model setting. A role can choose another model at the same provider without changing its route. Replanning uses the planner assignment. Unused providers can remain unconfigured; every used provider needs its own key and selected model ID.

To try a stronger planner and faster executor, set their model IDs and, if necessary, routes independently. All roles use DeepSeek when overrides are blank. The gateway never silently changes providers. Model price is not a quality guarantee; evaluate the complete run, including review, writing, retries, and repairs. Usage is recorded when the provider reports it; no monetary estimate is invented without verified pricing.

Provider endpoints are `https://api.deepseek.com/v1` and `https://api.openai.com/v1`. The adapter uses JSON-schema instructions, local Pydantic validation, at most one structured-output repair, and bounded retries for transient failures. SDK retries are disabled to avoid multiplying retry budgets.

## Source modes

`RESEARCH_SOURCE_MODE=fixture` is the default. The packaged corpus includes hosted/self-hosted operations, migration and release notes, a TLS guide, contradictory historical/current backup policies, and an inaccessible study. All are synthetic teaching documents under `research.example`, frozen as of 2026-12-01. The brief and manifest label this explicitly. These documents establish no facts about real vendors or current prices.

Set `RESEARCH_SOURCE_MODE=web` for public HTTP(S) HTML/text retrieval:

- Supply `seed_urls` in `RESEARCH_REQUEST` to research known documents without a search API key.
- Set `BRAVE_SEARCH_API_KEY` to enable live discovery through Brave Search.
- Without discovery or seeds, the agent asks for the missing input before making model calls.

Fetching a short document (up to 3,000 stored text characters) automatically registers its exact body as evidence, reducing model calls spent copying text. Search snippets are discovery hints. A source becomes citable only after fetching and exact excerpt registration. Models cannot fetch invented URLs: the URL must come from the request, a provided fixture catalog, or an observed search result. Retrieval checks destination addresses and redirects, limits response size and extracted text, and rejects unsupported types and non-public destinations. It does not authenticate to sites, process PDFs, or bypass inaccessible content.

The fetcher accepts at most 1 MB per response and stores at most 24,000 normalized text characters. Executor context uses a bounded selection of sources and evidence; it may not include every part of a long document. Partial source coverage must remain a limitation. Public-address checks are application defenses, not a substitute for network isolation; system DNS resolution and synchronous callbacks cannot be forcibly interrupted by Python's deadline check.

## Plan, task, and evidence output

Each run writes `outputs/<run_id>/`:

| File | Contents |
| --- | --- |
| `brief.md` | Findings, recommendation, assumptions, gaps, and citations with exact excerpts |
| `manifest.json` | Request, plan, revisions, task outputs, superseded history, source text and hashes, evidence locations, models, limits, counts, usage, terminal status |
| `events.jsonl` | Task progress, tool actions/errors, rejected submissions, reviews, revisions, and stop reason |

The manifest is written before Markdown rendering so a rendering failure preserves the audit record. Output folders are ignored by Git. Artifacts support inspection; persistent resume is not implemented.

Evidence references must exist, excerpts must match stored text at their recorded locations, and accepted work cannot depend on superseded evidence. When a successful task reveals a contradiction, review can accept that result and replan future work without reexecuting it. Invalid submissions receive bounded correction feedback. Repeated searches can replay their cached observations once without another tool request; repeated lack of progress stops predictably.

These checks establish provenance. They do **not** prove that a source is true, every claim follows from its citation, or the recommendation is sound. Semantic review is performed by an LLM and can miss errors; verify important conclusions before relying on them.

## Execution limits

Defaults are 10 task attempts, 12 actions per task, 30 external tool calls, 50 model attempts, 3 revisions, 300 seconds, and 48,000 context characters per model request including schema/repair instructions. Existing `.env` values override defaults; migration does not change that file.

All roles share one monotonic deadline and counters. Model retries and repairs count as model attempts; source search/fetch requests count as external tool calls. Extraction and submission consume task actions. The runtime reserves a final model attempt and a small time allowance for writing, then falls back to a deterministic partial report if writing cannot run. A writer cannot upgrade an incomplete run to complete.

## Verification and evaluation

```powershell
uv run pytest
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run python scripts/evaluate.py
```

Current verification: **92 offline tests pass**, Ruff lint/format and mypy pass, and a full live DeepSeek run from `main.py` completes. See the acceptance record for exact scope and pending external checks. The test suite isolates provider variables and blocks sockets. The offline evaluation compares scripted plans with a fixed two-task baseline on the same corpus, exercises role bindings, and records controlled contradiction-driven replanning. It validates runtime behavior, not LLM planning quality, cost savings, or live performance.

For explicit real provider/source checks:

```powershell
uv run python scripts/verify_live.py
```

This script makes real model requests using configured credentials, writes run artifacts, and updates the live evaluation report. It tests three naturally generated research plans, a fixed baseline, a clearly labeled seeded replanning case, configured providers, and a public documentation seed. With distinct planner/executor assignments configured, live evaluation also runs a paired all-DeepSeek versus configured-role comparison. Missing credentials or blocked source access remain unverified; they are not inherited from old results.

See [offline evaluation](docs/research-evaluation-offline.json), [latest live evaluation](docs/research-evaluation-live.json), [initial live observations](docs/research-evaluation-live-initial.json), and [acceptance notes](docs/research-verification.md). Generated reports record usage without a pricing table. Scripted role-split results do not establish real quality or cost differences between models.

The original customer-support design, checklist, and historical verification remain in [plan-v1.md](docs/plan-v1.md), [todo-v1.md](docs/todo-v1.md), and [verification-results.json](docs/verification-results.json). Those results do not verify this research agent.

## Extending the agent

Add a source adapter implementing `search`, `fetch`, `description`, and `close`, then inject it into `run_research`. Keep evidence registration and URL validation at the tool boundary. Add an executor action only with typed arguments, deterministic validation, dispatch, prompts, and failure-path tests. Research objectives belong in generated plans, not new hardcoded routing branches.

The first version executes sequentially. It has no background workers, embeddings, conversation memory, persistent resume, or outbound business actions. Parallel research and richer document formats can be evaluated after the current task/evidence contracts are reliable.
