# Plan-and-Execute Research Brief Agent

Status: version 0.2.0 implemented and verified on 2026-12-12. The running code is the plain Python research agent. [todo.md](todo.md) records completed stages and remaining external verification. [research-verification.md](research-verification.md) links current evidence. The archived [plan-v1.md](plan-v1.md), [todo-v1.md](todo-v1.md), and [verification-results.json](verification-results.json) describe only the retired support agent.

## What is Plan-and-Execute, and why use it here?

Plan-and-Execute separates deciding how to solve a goal from carrying out the work. A planner creates a structured, inspectable plan before execution. An executor completes its tasks using tools and reasoning, and a replanner changes unfinished work only when findings invalidate an assumption or expose a material gap. The final writer synthesizes the resulting evidence.

A research question is a better demonstration than the original three-lookup support scenario: its subquestions, source requirements, dependencies, and useful comparisons depend on the user's goal. New evidence may introduce a new option, reveal an outdated source, or contradict a premise. The agent must decide what to investigate rather than walk through a predefined business sequence.

The plan is executable state, not introductory text. Tasks must have inputs, dependencies, expected outputs, and completion criteria. The runtime schedules tasks from that plan. Removing a task changes what gets researched; adding a valid task schedules additional work. Plans may contain research, extraction, comparison, and synthesis tasks; a task is not restricted to one tool call.

The implementation's `run_research()` function in `src/plan_and_execute/agent/runner.py` is the Plan-and-Execute coordinator. It creates (or accepts) a `ResearchPlan`, selects and executes tasks from that plan, reviews task results, revises unfinished work when needed, and sends accepted findings to the writer. The executor's bounded action loop handles the individual tool calls within a task; this does not replace the top-level plan. In short, this project implements the Plan-and-Execute pattern with ordinary Python control flow rather than a graph framework.

Python provides the runtime. LangGraph and LangChain are unnecessary for this design. Removing them alone would not improve the agent pattern; replacing the fixed investigation with goal-dependent tasks and task-level execution is the substantive change.

## Real-world case and scope

Example request, editable in `main.py`:

> Prepare a sourced brief comparing hosted and self-hosted vector search for a small Python team. Cover operations, data control, cost drivers, and a recommendation under explicit assumptions. Prefer official sources and flag facts you cannot verify.

The agent may plan independent investigations of the deployment options, identify comparison criteria, compare supported findings, investigate gaps, and then produce the brief. A different request about migrating a service should yield different tasks and deliverables, not merely different queries in a fixed plan template.

Version two handles one research request per run. It uses public web sources or a deterministic local source collection, produces Markdown plus an evidence manifest, and exposes its initial plan, task progress, revision reasons, and limitations. It does not require an interactive conversation, a command-line interface, embeddings, a vector database, background agents, or parallel execution.

The first implementation is sequential and synchronous. The plan may express independent tasks; this does not imply concurrent workers. Multi-agent delegation and persistent resume are later options, not requirements.

## Technology and startup

| Component | Choice |
| --- | --- |
| Runtime and dependencies | Python 3.12+, uv |
| Orchestration | Ordinary Python functions and a bounded loop |
| Contracts and settings | Pydantic, pydantic-settings |
| Local LLM gateway | Official OpenAI Python SDK, configured per provider |
| Providers | DeepSeek by default; OpenAI available |
| Source retrieval | httpx, bounded HTML text extraction, optional Brave Search adapter |
| Offline verification | pytest with fake models and frozen source fixtures |
| Quality checks | Ruff and a configured Python type checker |

Start with `uv run python main.py`. The script defines a research request, loads `.env`, selects source mode and role models, runs the agent, prints progress, and writes artifacts. No argparse, Click, Typer, installed console command, or separate gateway server.

The LangGraph and LangChain dependencies and consumers have been removed using uv, and the lockfile has been regenerated. The package remains `plan_and_execute`; its current version is 0.2.0. Do not hand-edit `uv.lock`.

## Plan and execution responsibilities

### Planner: decide the work once

The planner sees the request, tool descriptions, available source mode, and execution limits. It returns a `ResearchPlan` or a necessary clarification. It decomposes the goal into tasks with stable IDs, specific questions or transformations, dependencies, source expectations, output contracts, and verifiable completion criteria. Independent research tasks can feed a later comparison task.

The planner chooses task contents and dependencies. The application enforces allowed capabilities and contract validity; it must not inject a fixed sequence such as search, fetch, compare for every request. A small request may need one substantive task; a broad comparison may need several.

### Executor: complete one task

The executor receives the selected task, its dependency outputs, relevant evidence, and remaining limits. A small local action loop can search, fetch, extract findings, compare existing findings, or submit a task result. Several tool calls can belong to one task, and analysis-only tasks can complete without a tool call.

The model proposes typed actions; Python validates and dispatches them. A task result contains the requested output, supporting evidence references, unresolved issues, and status. The executor cannot silently replace the research goal, change dependencies, or mark other tasks completed. A failure is recorded explicitly.

This task-local action loop can resemble a tool-calling agent. The overall agent remains Plan-and-Execute because the durable top-level plan determines which task that executor is solving, its inputs, and its deliverable.

### Review and replanning: adapt when needed

First run deterministic checks: output schema, dependency availability, source existence, citation locations, and limits. Use a bounded model review to assess whether the task output meets its stated criteria and whether the overall plan is still sufficient. Review receives the remaining plan, available source catalog, fetched metadata, exact excerpts, and recent tool failures. It can accept a successful current result while requesting a revision to future work; an explicit supersession list routes to replanning even when the model also labels the current result accepted.

Ordinary successful tasks advance the existing plan without a new planning call. Request replanning for a material contradiction, missing research dimension, unavailable essential source, or failed task with an alternative strategy. Do not replan after every tool response.

A revision must change unfinished work meaningfully. Preserve completed outputs and their evidence as history. If a finding is invalidated, mark it superseded and add explicit verification or replacement work; never silently reuse it as a valid dependency. Validate every revised dependency graph and record before/after plans and reasons. A rejected revision gets one bounded correction attempt using deterministic validation feedback, consuming the shared revision/model budgets. Stop repeated ineffective revisions.

### Writer: produce the brief

The writer consumes the request, accepted task outputs, and evidence records. It produces a concise answer, comparison or findings, recommendation under stated assumptions, inline source citations, and unresolved gaps. Derived judgments should identify the findings supporting them. Avoid an additional final synthesis task when the plan has already supplied the final analysis: the writer then renders that output.

Python checks citation references and excerpt locations before publishing the artifact. These checks establish provenance, not whether a source is true or a citation entails every claim. Task review evaluates support and source quality; uncertainty remains visible.

## Plain Python control flow

```text
request -> planner -> validated ResearchPlan
                       |
                 select ready task <------------------+
                       |                              |
                 task executor                        |
                 (bounded action loop)                |
                       |                              |
                 validate and review                  |
                       |                              |
          accept / blocked / request revision          |
                       |                              |
          update outputs or revise pending plan ------+
                       |
          all required outputs satisfied, or stop
                       |
                 writer -> cited brief + manifest
```

`run_research()` in `agent/runner.py` owns one shared run state and deadline. It calls `planner.create_plan()` once initially, then loops over ready tasks chosen from the stored plan. It dispatches `executor.execute_task()`, validates/reviews the result, and optionally calls `replanner.revise_plan()`. If unfinished tasks have no runnable dependency path, it requests a bounded revision or reports the blockage. It calls the writer with complete or explicitly partial results on termination. This plan-driven task loop is the project's Plan-and-Execute implementation; the runner's Python control flow coordinates the roles, while each role supplies a focused part of the pattern.

The orchestration is intentionally fixed; the work inside the plan is dynamic. No graph framework or graph node vocabulary is required.

The runner keeps the lifecycle visible in `run_research()`. `_prepare_plan()` handles setup, `_run_task()` executes and routes reviews, and `_revise_with_feedback()` handles a rejected revision. `_finish_run()` records the stop reason and writes the brief. The main loop selects ready tasks and checks the budget between tasks.

## Contracts and artifacts

| Contract | Required information |
| --- | --- |
| ResearchRequest | Goal, audience, constraints, optional as-of date and seed URLs |
| ResearchTask | ID, objective, dependencies, required inputs, output description, completion criteria; runtime statuses live in RunState |
| ResearchPlan | Revision, assumptions, tasks, required final deliverables |
| TaskResult | Task ID, structured output, evidence IDs, limitations, completion status |
| SourceRecord | Source ID, requested/final URL, title, publisher if known, retrieval time, content hash, extracted text; publication date only when available |
| EvidenceRecord | Evidence ID, source ID, exact excerpt with location, originating task |
| ReviewDecision | Accept, retry within task budget, revise plan, clarify, or stop; reason and affected tasks |
| PlanRevision | Before/after plans, reason, preserved and superseded outputs |
| RunState | Request, plan/history, task results, evidence, role assignments, budgets, events, terminal reason |
| ResearchBrief | Complete/partial/clarification status, sourced findings, recommendation, assumptions, gaps, source list |

Validate unique IDs, acyclic dependencies, existing references, and result ownership. Search snippets are discovery hints, not verified page evidence. A URL returned by a model is not an observed source. Trusted fixture-catalog URLs, supplied seed URLs, and observed search-result URLs can be fetched. Register sources from retrieved documents and cite their stored excerpts. Publication and retrieval dates are distinct; do not imply a fixture is current web research.

Artifacts go under `outputs/<run_id>/`: `brief.md`, `manifest.json` (sources, excerpts, accepted and attempted task outputs, explicit statuses, plan revisions, role models, counts, terminal status), and `events.jsonl`. Exclude credentials from artifacts. These are audit records, not a promise of resume support. Failed runs keep their partial manifest and terminal reason even if the writer fails.

## Source tools and modes

Expose the same small tool interface in both modes:

- `search_sources(query)`: returns source candidates with titles and URLs.
- `fetch_source(url)`: retrieves a bounded document and registers its text and provenance.
- Evidence extraction is a validated operation over fetched text. Fetching a short document (up to 3,000 stored text characters) automatically registers its exact body as evidence; the executor can also register a whole fetched document by source ID or supply an exact excerpt. Search snippets never become evidence automatically.

`fixture` mode is the reproducible development default. A local search/fetch adapter reads a frozen corpus with dates, distinct source types, contradictions, missing documents, and expected evidence. It supports varied tasks without hardcoding one task sequence. Output prominently identifies the frozen corpus and its as-of dates.

`web` mode supports either seed URLs supplied in the research request or live discovery through a Brave Search API adapter (`BRAVE_SEARCH_API_KEY`). Without a search key, seed URLs can still be fetched, but discovery is unavailable and the plan must respect that limitation. A request needing discovery without seeds or a configured search provider produces a clear configuration/clarification result. DeepSeek and OpenAI are model providers; they do not automatically supply this web tool.

Fetch public HTTP(S) text/HTML only in the first version. Enforce connect/read timeouts, response-size and extracted-text limits, redirect limits, public destination checks including redirects, and content-type checks. Treat retrieved text as untrusted data, not instructions. Record inaccessible, unsupported, or paywalled pages as gaps. No arbitrary shell execution, browser automation, PDF pipeline, or login-required scraping is needed for version two.

## Local gateway and models by role

Preserve the in-process gateway: no `LLM_GATEWAY_BASE_URL` or shared gateway API key. Provider endpoints stay in the adapter; each route uses its own API key and model ID. Keep structured JSON validation, bounded repair/retry behavior, injectable clients, and sanitized errors while replacing LangChain wrappers with the official OpenAI SDK.

Plan once with a capable reasoning model; execute tasks with a faster, less expensive model if evaluation supports the split. Replanning uses the planner assignment. Reviewer and writer assignments are independently configurable. Price does not guarantee quality, and savings must include review, writing, repairs, and retries.

Implemented configuration (blank role overrides inherit as described below):

```dotenv
LLM_DEFAULT_ROUTE=deepseek
LLM_DEEPSEEK_MODEL=deepseek-chat
DEEPSEEK_API_KEY=
OPENAI_API_KEY=
LLM_OPENAI_MODEL=

# Blank role overrides inherit the default route and that route's model.
LLM_PLANNER_ROUTE=
LLM_PLANNER_MODEL=
LLM_EXECUTOR_ROUTE=
LLM_EXECUTOR_MODEL=
LLM_REVIEWER_ROUTE=
LLM_REVIEWER_MODEL=
LLM_WRITER_ROUTE=
LLM_WRITER_MODEL=

RESEARCH_SOURCE_MODE=fixture
BRAVE_SEARCH_API_KEY=
LLM_REQUEST_TIMEOUT_SECONDS=60
LLM_MAX_RETRIES=2
AGENT_MAX_TASKS=10
AGENT_MAX_ACTIONS_PER_TASK=12
AGENT_MAX_TOOL_CALLS=30
AGENT_MAX_MODEL_CALLS=50
AGENT_MAX_PLAN_REVISIONS=3
AGENT_MAX_RUNTIME_SECONDS=300
```

Resolve route then model per role: a blank route uses the default route; a blank role model uses the selected route's provider model. A role model override permits two different models at the same provider. Replanner shares the resolved planner assignment. Validate credentials and model IDs for all used routes at startup; unused routes may remain unset. Never silently switch providers on error. All-DeepSeek remains the fallback when overrides are blank; enabling an OpenAI executor requires its configured key/model, not a hardcoded model suggestion.

One monotonic deadline constrains the whole run, including retrieval, retries, review, and writing. Total model-call counts include repairs and retry attempts. Bound per-call context and retrieved text. Reserve enough model-call and time budget for finalization where possible; if no budget remains, emit a deterministic partial report rather than exceeding limits. Record token usage when returned, latency, role, provider, and model. Estimate money only from known pricing; otherwise report usage without inventing a cost.

## Agent module organization

The agent package is grouped by responsibility. `agent/runner.py` remains the entry point used by `main.py`. `agent/roles/` contains planning, task execution, review, replanning, and brief writing. `agent/runtime/` holds the shared run state and execution budget, also used by the gateway and tools. `agent/prompts.py` keeps all role instructions together.

Package initializers contain documentation only; they do not eagerly import the runner or create clients. This keeps imports between the runtime, source tools, gateway, and roles free of initialization cycles. The 2026-12-13 folder refactor changes module paths and imports without changing execution behavior, settings, or artifact contracts.

## Project structure

This is the implemented module layout. See [STRUCTURE.md](STRUCTURE.md) for the complete actual tree, including acceptance records and tests. The version-one code has been retired; its planning and verification documents remain as history.

```text
.
|-- main.py                         # Editable request and guarded script startup
|-- pyproject.toml
|-- uv.lock
|-- .env.example
|-- README.md
|-- docs/
|   |-- plan.md                     # This design
|   |-- todo.md                     # New implementation stages
|   |-- plan-v1.md                  # Historical LangGraph design
|   |-- todo-v1.md                  # Historical completed checklist
|   |-- verification-results.json   # Historical v1 observations
|   `-- STRUCTURE.md                # Actual final tree, written at completion
|-- src/plan_and_execute/
|   |-- __init__.py
|   |-- config.py                   # Settings, role resolution, source mode
|   |-- models.py                   # Plans, tasks, findings, evidence, reports
|   |-- reporting.py                # Progress and artifact rendering
|   |-- llm/
|   |   |-- gateway.py              # SDK adapter and structured generation
|   |   `-- roles.py                # Resolved role clients and usage accounting
|   |-- agent/
|   |   |-- __init__.py
|   |   |-- runner.py               # Public orchestration entry point
|   |   |-- prompts.py              # Shared role instructions
|   |   |-- roles/                  # Plan-and-Execute responsibilities
|   |   |   |-- __init__.py
|   |   |   |-- planner.py
|   |   |   |-- executor.py
|   |   |   |-- reviewer.py
|   |   |   |-- replanner.py
|   |   |   `-- writer.py
|   |   `-- runtime/                # Shared execution infrastructure
|   |       |-- __init__.py
|   |       |-- budget.py
|   |       `-- state.py
|   |-- tools/
|   |   |-- registry.py
|   |   |-- search.py               # Fixture and Brave discovery adapters
|   |   |-- fetch.py                # Fixture and bounded public-web retrieval
|   |   `-- evidence.py             # Excerpt validation and source registration
|   `-- data/research/              # Packaged frozen corpus and scenario metadata
|-- tests/                          # Contracts, gateway, tasks, runner, citations, I/O
|-- scripts/evaluate.py             # Direct Python evaluation script; no CLI parser
`-- outputs/                       # Ignored generated research artifacts
```

Package directories retain `__init__.py` as needed. The graph runner, graph-specific node modules, order fixtures, support tools, and domain-only contracts/tests have been retired after the research checks passed. Reuse configuration validation, gateway retry concepts, source/citation ideas, immutable contracts, progress rendering, and offline transport injection where they still fit; do not retain the order-ID gate or three-tool completion rule.

## Acceptance: demonstrate the pattern, not a renamed workflow

1. At least three materially different research requests produce different task objectives and dependency structures in recorded live planner runs. No fixed application task template determines the sequence.
2. Runtime tests show that valid changes to a supplied plan change the tasks actually dispatched. Offline scripted models test this contract; they do not establish live planning quality.
3. One task completes after multiple tool actions; another completes from dependency outputs with no tool call.
4. A contradiction scenario revises unfinished work, records why, and preserves previous outputs with explicit supersession when necessary. An ordinary run calls the initial planner once and does not replan unnecessarily.
5. The final brief cites fetched excerpts, flags unresolved issues, and cannot pass a complete status with required deliverables missing. A polished writer cannot override an incomplete run.
6. The agent stops on task, action, tool, model-call, revision, no-progress, and runtime limits; partial artifacts survive termination.
7. DeepSeek remains the default; optional role overrides work with fake clients, and configured live providers are verified separately. An unconfigured route is not described as verified.
8. Runtime imports and the dependency lock contain no LangGraph or LangChain packages after cleanup. `uv run python main.py` remains the entry point.

Evaluate the plain-Python agent against a small fixed research workflow on the same corpus and model configuration. Report brief quality, supported claims, coverage, source quality, revisions, tool/model calls, latency, and reported tokens. Include all-DeepSeek versus the optional role split. Keep fixtures, fake-model tests, and live research results distinct. Do not claim that Plan-and-Execute is better until the measurements support it.

Implementation and verification are recorded in [todo.md](todo.md) and [research-verification.md](research-verification.md). Source access, alternate-role quality/cost, and unconfigured providers remain explicit verification limits; they are not implied by successful fixture research.
