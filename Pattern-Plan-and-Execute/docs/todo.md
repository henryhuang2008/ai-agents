# Research Agent Implementation TODO

Status: version 0.2.0 implementation stages are complete within the verified scope on 2026-12-12. There are 92 passing offline tests, passing Ruff checks and mypy, a verified wheel, and a complete live DeepSeek main.py run. Three goal-specific live investigations, the fixed baseline, and controlled live replanning have successful observations. Two Stage 9 items remain pending for external access or distinct model configuration; see [research-verification.md](research-verification.md). Version-one counts are historical, not current results.

The user selected a research brief with sources as the new use case. Use Python, uv, `main.py`, a local gateway with DeepSeek default, optional OpenAI, and no LangGraph or LangChain in the target implementation. Keep `.env` untouched during the research-agent migration. The user approved implementation of the entire checklist on 2026-12-12. The shared parent instructions and project-specific `AGENTS.md` apply.

## Provider cleanup before migration

The user explicitly requested removal of the retired provider from the existing application. This maintenance change is separate from approval or implementation of the research-agent redesign. Only DeepSeek (default) and OpenAI remain in scope. Provider routes, settings, tests, environment templates, live-check selection, documentation, and retired-provider report entries are cleaned up together. No research-agent stages are marked complete by this change. Cleanup verification: 203 offline tests pass; Ruff lint and formatting checks pass. The local environment was edited only to remove retired-provider entries and, if selected, restore the default route to DeepSeek. No live provider calls were made.

## Stage 1 - Confirm the redesign and migration baseline

- [x] Obtain approval of `plan.md` and this checklist before source changes.
- [x] Inventory reusable contracts, provider settings, gateway tests, reporting, and limits.
- [x] Record the actual current baseline, Python/environment state, and offline test results; do not assume the historical count is still current.
- [x] Identify graph-only and order-only modules/tests to retire after replacement.
- [x] Define typed core interfaces for planner, task executor, source tools, and role models without embedding a fixed research task sequence.

Done when: the redesign is approved and the migration boundary and baseline are recorded. This stage does not remove the working application.

## Stage 2 - Replace the LLM transport and add role routing

Depends on Stage 1.

- [x] Replace LangChain message/client usage with the official OpenAI SDK while retaining a replaceable structured-model protocol.
- [x] Preserve DeepSeek/OpenAI endpoints, provider keys, default route selection, sanitized errors, and bounded structured-output repair.
- [x] Implement route and model overrides for planner, executor, reviewer, and writer; replanner uses planner assignment.
- [x] Allow different role model IDs at the same provider; blank values inherit as described in the plan.
- [x] Validate every used role's credentials and model configuration; leave unused providers optional.
- [x] Count model attempts, retries, repairs, reported token usage, and latency by role under shared limits.
- [x] Extend `.env.example` without changing the user's `.env` or introducing gateway-server variables.
- [x] Verify routing, SDK payloads, failure classification, retry bounds, and deadlines with fake transports.

Done when: role selection and structured generation work offline without LangChain imports in the gateway. Dependency removal waits until all consumers are migrated.

## Stage 3 - Define research contracts and frozen source scenarios

Depends on Stage 1; can be prepared before live access exists.

- [x] Define request, plan, task, task output, review, revision, source, evidence, run state, and brief contracts.
- [x] Validate task IDs, dependencies, cycles, output ownership, evidence references, and required deliverables.
- [x] Support tasks with multiple tool actions and analysis tasks using dependency outputs only.
- [x] Model failed, blocked, completed, and superseded work explicitly; keep revision history and stale-output references.
- [x] Create frozen research corpora for a comparison, a migration assessment, and a factual synthesis request.
- [x] Include contradictory sources, an outdated document, inaccessible content, missing discovery, and an unanswerable requirement.
- [x] Record provenance, source dates when known, expected findings, and corpus as-of dates. Do not present fixture output as live research.

Done when: contracts and corpora validate and describe expected evidence without prescribing one universal plan.

## Stage 4 - Implement source discovery, retrieval, and evidence

Depends on Stage 3.

- [x] Implement interchangeable fixture and live source adapters with common search/fetch results.
- [x] Implement optional Brave Search discovery using `BRAVE_SEARCH_API_KEY`; support seed-only web research without that key.
- [x] Return a clear limitation when the request requires unavailable discovery rather than inventing URLs.
- [x] Fetch bounded public HTTP(S) HTML/text with timeouts, size/type checks, redirect checks, and public destination validation.
- [x] Normalize extracted content, register source IDs, hash content, and record requested/final URLs and retrieval times.
- [x] Validate exact evidence excerpts and locations against stored source text; keep search snippets separate from fetched evidence.
- [x] Deduplicate source retrieval and record inaccessible/unsupported pages as structured results.
- [x] Test redirects, blocked destinations, oversized/unsupported pages, unavailable sources, evidence locations, and adapter parity using mocked HTTP.

Done when: research tools produce verifiable evidence in fixture mode and deterministic HTTP tests, with live access separately identified.

## Stage 5 - Implement the planner and task executor

Depends on Stages 2-4.

- [x] Implement a planner prompt and schema that derive subquestions, dependencies, outputs, and completion criteria from the request.
- [x] Supply tool capabilities, source mode, and limits; permit clarification only when necessary.
- [x] Validate plans without inserting hardcoded business tasks or a mandatory search/fetch/compare sequence.
- [x] Implement the task-local action loop with typed search, fetch, evidence extraction, and task-result submission.
- [x] Give the executor only the current task, necessary dependency outputs, relevant evidence, and remaining budgets.
- [x] Prevent the executor from rewriting the top-level plan or declaring unrelated tasks complete.
- [x] Verify a multi-action research task and a tool-free comparison task using fake models and real fixture tools.

Done when: a generated plan controls actual task execution and task completion is distinct from individual tool completion.

## Stage 6 - Add review, replanning, and the plain Python runner

Depends on Stage 5.

- [x] Implement deterministic task/result checks plus bounded semantic review against task completion criteria.
- [x] Distinguish local retries from material plan revisions; ordinary progress must reuse the plan.
- [x] Revise unfinished tasks on contradictions, evidence gaps, or failed strategies; record before/after plans and reasons.
- [x] Preserve completed outputs as history; explicitly supersede invalidated findings and block stale dependencies.
- [x] Implement `runner.py` as an ordinary sequential loop with plan-derived scheduling and no graph APIs.
- [x] Handle no runnable task, repeated actions, unchanged replans, and unsatisfied deliverables without infinite loops.
- [x] Enforce task, per-task action, total tool/model, revision, context, and runtime limits across all roles and tools.
- [x] Reserve finalization budget where feasible; produce a deterministic partial result when model finalization cannot run.
- [x] Verify plan-dispatch causality, no-replan normal success, contradiction-driven revision, preserved evidence, and every stop path offline.

Done when: the runner adapts to runtime plans, preserves an audit trail, and terminates under controlled failures.

## Stage 7 - Build the cited brief and script startup

Depends on Stage 6.

- [x] Implement writer inputs from accepted outputs and evidence; keep assumptions, recommendations, and gaps visible.
- [x] Require existing source/evidence references and valid excerpt locations; review claim support without claiming mechanical checks prove truth.
- [x] Prevent a writer from promoting an incomplete run to complete.
- [x] Render `brief.md`, `manifest.json`, and `events.jsonl` under an ignored per-run output folder.
- [x] Preserve partial artifacts and stop reasons even after writer or reporting failure; exclude credentials.
- [x] Replace the order request in `main.py` with an editable research request and optional seed URLs.
- [x] Load `.env` next to the script, resolve role clients and source mode, run the Python runner, and print progress/output paths.
- [x] Keep import-safe startup, meaningful exit status, and `uv run python main.py`; add no CLI parser.

Done when: the complete fixture-backed research run is usable from `main.py` and produces inspectable source-linked artifacts.

## Stage 8 - Retire LangGraph and the support-only implementation

Depends on Stage 7 and passing replacement checks.

- [x] Remove obsolete `agent/graph.py`, graph-specific node modules, support tools, and domain-only contracts/fixtures.
- [x] Replace graph/order tests with research acceptance tests; retain reusable gateway/configuration failure coverage.
- [x] Remove `langgraph`, `langchain-core`, and `langchain-openai` using uv; regenerate and check the lockfile.
- [x] Verify installed dependencies and source imports contain no LangGraph or LangChain packages.
- [x] Verify packaged research resources load outside the project working directory and `.env` is excluded from artifacts/packages.
- [x] Run the required offline suite, Ruff checks, and configured type checker; record the actual results.

Done when: the executable research application and its dependency graph no longer require either framework. Archived version-one documents may still mention them.

## Stage 9 - Evaluate planning quality and model choices

Depends on Stage 8. Offline evaluation needs no credentials; live checks require configured services.

- [x] Add an import-safe `scripts/evaluate.py` with editable configuration, no CLI parser, and reproducible output.
- [x] Compare the agent with a simple fixed research workflow using the same corpus and model assignment.
- [x] Measure supported findings, requirement coverage, source quality, invalid citations, revisions, calls, tokens, latency, and termination outcomes.
- [ ] Compare all-DeepSeek with an actual stronger-planner/faster-executor configuration; include all review/writer/retry costs. The scripted role comparison and conditional live comparison runner are implemented and tested. A real comparison remains pending because planner and executor are currently the same configured model; no alternative model or pricing is invented.
- [x] Run live planner checks for at least three distinct goals and inspect meaningful differences in task objectives and dependencies.
- [x] Verify a real multi-action task, a tool-free synthesis task, and a recorded evidence-triggered plan revision.
- [x] Distinguish naturally generated live plans, controlled seeded replan tests, and scripted offline tests in the report.
- [ ] Finish external live source/provider verification. DeepSeek passed. OpenAI and Brave Search are unconfigured, and public-web preflight was blocked because the host resolved to a non-public destination. Mocked HTTP/redirect/address checks and seed-only startup behavior pass; live web compatibility remains unverified.
- [x] Estimate cost only with reported usage and verified pricing. Avoid asserting superiority or savings without evidence.

Done when: results show what planning changes, where it helps, and what remains unverified. Missing live checks remain unchecked rather than inheriting version-one results.

## Stage 10 - Finish documentation and acceptance

Depends on Stages 8-9, with unresolved checks explicitly recorded.

- [x] Rewrite README around the research agent, source modes, `.env`, role overrides, `main.py`, examples, and limitations.
- [x] Synchronize `plan.md` with implemented decisions and actual acceptance evidence.
- [x] Create `docs/STRUCTURE.md` with the actual final tree and module responsibilities.
- [x] Synchronize the applicable project-structure instructions as required by the parent `AGENTS.md`.
- [x] Document citation/provenance checks versus semantic claim verification, frozen corpus dates, inaccessible sources, and partial results.
- [x] Link representative initial plans, task traces, revised plans, and final briefs without exposing secrets.
- [x] Review every acceptance item in `plan.md`; leave missing work or unavailable live verification visibly pending.
- [x] Mark only implemented and verified items complete; retain historical version-one documents and results as history.

Done when: the docs describe the executable implementation accurately and the completed checks substantiate the Plan-and-Execute pattern.

## Verification record and remaining work

- Baseline before migration: 203 offline tests passed on Python 3.12.10. Current implementation: 92 offline tests pass; Ruff lint/format and mypy pass.
- Stages 1-8 replaced the transport, contracts, tools, orchestration, startup, and domain code. LangGraph/LangChain packages are absent from the source imports, lockfile, and installed environment.
- A built 0.2.0 wheel contains the research corpus, excludes `.env` and retired graph modules, and loads its resources outside the repository. `.env` remained byte-for-byte unchanged during migration.
- Stage 9 has ten completed scripted runs, three completed naturally generated live research runs, a completed fixed baseline, and a completed controlled live replan. Scripted evidence, live-model/frozen-source evidence, and actual web-source verification are labeled separately.
- The real `uv run python main.py` run completed four generated tasks with 25 model attempts, nine tool calls, six task attempts (including local retries), and no plan revision. Its final synthesis used no tool call.
- The latest controlled live case made one revision. Earlier failed attempts remain in the evaluation history and historical report files. These single observations establish functionality, not reliability rates or superiority over a simpler workflow.
- Stage 10 synchronized README, this plan/checklist, `STRUCTURE.md`, project-specific `AGENTS.md`, acceptance notes, and reviewable examples. The shared parent instructions were preserved for other projects.

The two unchecked Stage 9 items are configuration/access dependent. Configure a distinct role model to run the actual model comparison, configure OpenAI/Brave where desired, and use an environment in which intended public source hosts resolve to public addresses before completing their live checks. No missing secret is requested or stored in documentation.

## Agent folder organization - 2026-12-13

Authorized by the user's request to organize `agent/` by responsibility. Preserve the Python runner, behavior, configuration, and output contracts.

- [x] Group the five role implementations under `agent/roles/` and shared budget/state under `agent/runtime/`.
- [x] Update imports in the application, tools, gateway, evaluation scripts, and tests; keep `agent.runner.run_research` as the entry point.
- [x] Synchronize the current plan, README, structure document, and project-specific agent instructions.
- [x] Verify existing offline tests, Ruff lint/format, mypy, and the wheel package after the moves; make no live model requests.

Verification on 2026-12-13: 92 offline tests pass; Ruff lint and formatting pass; mypy passes for 28 application/script modules. The wheel includes the roles/runtime packages, excludes the seven former flat module paths, and imports its runner, role functions, runtime classes, and corpus outside the repository. No live model requests were made for this structural refactor.

## Simplify runner routing - 2026-12-17

- [x] Extract plan setup, task review routing, and revision feedback into named helpers.
- [x] Preserve run limits, progress events, result handling, and the public entry point.
- [x] Run offline checks and synchronize the architecture documentation.

Verification on 2026-12-17 showed 92 offline tests passing. Ruff lint and formatting checks passed, and mypy found no issues in 28 source files. No live model requests were made for this refactor.
