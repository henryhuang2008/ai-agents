> Historical plan/checklist, superseded by [the simplified plan](../../plan.md) on 2026-12-13.

# Implementation TODO

Status: Stages 1–6 are implemented; Stage 7 automated verification and the live DeepSeek smoke test are complete; Stage 8 handoff is complete. Human quality assessment remains pending. The Stage 1 Git commit remains pending because this folder is not a Git repository.

Earlier verification notes record the state when each stage completed; the newest completed stage describes current workflow capabilities.

Reference: [Implementation plan](plan.md).

## Agreed scope

- Python 3.12+, uv, DeepSeek, LangGraph, and Pydantic.
- LangChain's `langchain-deepseek` integration (`ChatDeepSeek`) for DeepSeek calls, with `langchain-core` for prompts and messages.
- Local policy RAG using structured filtering first; no vector database initially.
- Plain `main.py` entry point, run with `uv run main.py`; no CLI argument parsing.
- Customer-support demonstration using fictional orders and policies.
- Five routes: `direct`, `rules`, `clarify`, `reflect`, and `human_review`.
- At most two revisions after the initial draft, with at most three review calls.
- No actual refunds, outbound messages, or order changes.

## Stage overview

| Stage | Deliverable | Depends on |
| --- | --- | --- |
| 1. Project foundation | Runnable script and reproducible environment | Nothing |
| 2. Data and policy contracts | Validated facts, policies, graph state, and fixtures | Stage 1 |
| 3. Local policy RAG | Applicable, traceable evidence for decisions | Stage 2 |
| 4. Routing and simple paths | Deterministic decisions and clear outcomes | Stages 2–3 |
| 5. DeepSeek integration | Validated drafting/review provider | Stages 1–3 |
| 6. LangGraph and reflection | Complete graph with bounded revision | Stages 4–5 |
| 7. Verification and evaluation | Tested routes, limits, and evidence handling | Stage 6 |
| 8. Demo and documentation | Usable examples and documented limitations | Stage 7 |

Tests should accompany each stage. Stage 7 verifies the complete workflow rather than postponing all checks until the end.

## Stage 1 — Project foundation

Goal: Establish a small Python project that can run through `main.py`.

- [x] Create `pyproject.toml` with Python 3.12+ and a package configuration supporting imports from `src/reflection_agent`.
- [x] Add runtime dependencies: `langgraph`, `langchain-deepseek`, `langchain-core`, and `pydantic`. Application code uses LangChain rather than a direct OpenAI SDK client.
- [x] Add development dependencies: `pytest`, `ruff`, and `pyright` (type checks required by the parent project instructions).
- [x] Generate `uv.lock` for reproducible dependency resolution using uv.
- [ ] Commit `uv.lock` when a Git repository is available. No repository was initialized or commit created in this stage.
- [x] Create the package skeleton and a `main.py` with a `main()` function and standard entry-point guard.
- [x] Add script variables for example selection, route-only inspection, and explicitly selected mock/live execution.
- [x] Create configuration for the DeepSeek model, credentials, optional endpoint override, timeouts, retry limits, and revision limits; map settings to supported `ChatDeepSeek` parameters.
- [x] Add `.env.example` with placeholder credentials and `.gitignore` entries for secrets, environments, and caches.
- [x] Keep route-only and deterministic paths usable without a DeepSeek API key; check credentials only when needed.

Exit criteria:

- [x] `uv sync` installs the project and dependencies.
- [x] `uv run main.py` starts successfully with a deterministic example and no credentials.
- [x] Importing `main.py` does not start a workflow or make a network request.

Verification: 9 offline tests pass; Ruff lint and format checks pass; Pyright reports zero errors. The installed `ChatDeepSeek` configuration fields were checked for the model, key, endpoint, timeout, and retry mapping. No live DeepSeek call was made. The initial example is a fixed fictional record, not the Stage 4 router or Stage 6 graph. Sandbox verification used `UV_CACHE_DIR=.uv-cache`, `uv run --locked --offline`, and elevated network access for the initial dependency download.

## Stage 2 — Data models, policies, and fixtures

Goal: Keep customer claims, verified facts, and authoritative policies distinct.

- [x] Define Pydantic models for `Ticket`, `OrderFacts`, `Policy`, `Evidence`, `RouteDecision`, `Draft`, `Review`, and `WorkflowResult`.
- [x] Preserve source references for verified order facts; never treat extracted customer claims as verified records.
- [x] Define policy IDs, section IDs, versions, effective dates, region/product applicability, conditions, exceptions, and approval limits.
- [x] Define graph state containing the ticket, facts, evidence, route history, current draft, review issues, counters, and result.
- [x] Define reason codes and explicit final statuses for answered, clarification needed, human review, and technical failure.
- [x] Document fictional return and warranty terms, including day boundaries, date basis, and return conditions.
- [x] Add fictional extended-protection terms with an interpretation-heavy example and a clearly deterministic example.
- [x] Create examples for tracking, routine return, missing information, complex coverage, unresolved delivery dispute, and authority limits.
- [x] Store expected routes and evidence references separately from the runtime inputs for evaluation.

Exit criteria:

- [x] Fixtures validate and use stable IDs and reproducible dates.
- [x] Invalid dates, incomplete policy definitions, and malformed model output have explicit validation errors.
- [x] Demo data is clearly labeled fictional.

Verification: All 40 offline tests pass (9 foundation tests and 31 data-contract cases); Ruff lint/format and Pyright pass. Eight runtime fixtures and four versioned policies validate. Evaluation labels and minimum evidence references live separately in `examples/expected_routes.json`. `main.py` reads the validated tracking fixture; it still uses a fixed demonstration route, not an implemented router. Policy assumptions and fixture semantics are documented in [sample-policies.md](../../sample-policies.md). No live LLM call was made.

## Stage 3 — Local policy retrieval (RAG)

Goal: Retrieve relevant policy evidence before deciding eligibility or generating an answer.

- [x] Implement a local policy loader and retrieval function in `retrieval.py`.
- [x] Filter by intent, product, region, purchased coverage, and policy effective dates using known facts.
- [x] Return relevant policy sections with identifiers, source paths, versions, and applicability details.
- [x] Include applicable exceptions and cross-referenced protection/warranty provisions.
- [x] Distinguish no applicable policy, missing applicability information, and conflicting policy evidence.
- [x] Provide retrieval-specific clarification/human-review decisions for missing details, unavailable authoritative evidence, and unresolved policy conflicts. General routing remains Stage 4.
- [x] Provide a single shared evidence-context contract for generation and review. Wire actual model calls to that snapshot in Stages 5–6.
- [x] Validate that cited references belong to the retrieved evidence; do not treat citation presence as proof that prose is correct.
- [x] Keep retrieval deterministic and local initially, without embeddings or a vector service.

Exit criteria:

- [x] Retrieval returns the expected policy sections for applicable fixtures, including relevant exceptions; tracking skips policies and missing order information blocks explicitly.
- [x] Wrong-region and expired policies are excluded when their applicability is known.
- [x] Missing metadata and empty retrieval never silently become a denial of coverage.

Verification: All 70 offline tests pass (30 retrieval cases added), Ruff lint/format pass, and Pyright reports no errors. Tests cover inclusive purchase-date windows, policy/section coverage, related-reference cycles and applicability, missing metadata/records, invalid catalogs, partial evidence, overlapping policy versions, citations, and script inspection. `main.py` supports all eight fixtures for retrieval inspection without API credentials. [retrieval.md](../../retrieval.md) documents boundaries and the shared-context API; provider calls and general routing are still pending.

## Stage 4 — Routing and deterministic paths

Goal: Reserve reflection for cases where additional review can help.

Route definitions, their differences, and a conditional route-change example are documented in [Implementation plan — Routes and precedence](plan.md#4-routes-and-precedence).

- [x] Preserve the route distinctions: direct/rules finish deterministically; clarify asks for facts; human review hands off; reflect selects the pending review path without claiming it has executed.
- [x] Implement route precedence: authority/unresolved evidence → missing facts → direct/rules → interpretation requiring reflection.
- [x] Add structured reason codes and evidence references to every routing decision.
- [x] Implement `direct` using trusted facts and response templates, such as tracking status.
- [x] Implement `rules` using explicit policy calculations, including straightforward overlapping policies when their outcome is fully specified.
- [x] Implement `clarify` with focused questions for only the missing facts.
- [x] Implement `human_review` with a reason and evidence summary; do not automatically approve exceptions.
- [x] Implement initial `reflect` selection for supported cases that require interpretation.
- [x] Add basic validation for fields, references, allowed actions, and consistency with policy decisions.
- [x] Allow a repairable failed response check to change `direct` or `rules` into `reflect`.
- [x] Send missing evidence back to clarification/escalation rather than asking reflection to invent it.
- [x] Use observable signals rather than model confidence alone for routing.
- [x] Treat RAG as evidence retrieval supporting routes, not as a sixth route or an automatic trigger for reflection.
- [x] End the initial script on clarification; demonstrate follow-up routing with an updated fixture rather than implying automatic conversation resume.

Exit criteria:

- [x] All five routes can be inspected without calling DeepSeek.
- [x] Simple requests need no model drafting/review calls; templates are built locally.
- [x] Authority limits take precedence over a potentially useful reflection step.
- [x] Clear warranty eligibility stays on `rules`; policy overlap alone does not trigger reflection.
- [x] Examples show direct/rules completion and a tested unresolved-review escalation handoff contract. Actual review-budget execution remains Stage 6.

Verification: All 117 offline tests pass, Ruff lint/format pass, and Pyright reports no errors. All eight fixtures match their independent expected routes, reason codes, and minimum references. New checks cover policy day boundaries, refund limits and currencies, precedence over missing facts, focused clarification and fresh-run follow-up, standard-plan overlap, missing tracking records, validation-triggered reflection, and missing-authority/evidence handoffs. `main.py` returns terminal deterministic results or `reflection_pending`, with no unreviewed answer or model calls. [routing.md](../../routing.md) documents the APIs and conservative template validation.

## Stage 5 — DeepSeek provider and prompts

Goal: Isolate API behavior behind validated contracts.

- [x] Implement `providers/deepseek.py` using `ChatDeepSeek` from `langchain-deepseek`.
- [x] Use LangChain Core prompt templates and messages for evidence-grounded model calls; LangGraph orchestration remains Stage 6.
- [x] Verify model configuration, endpoint overrides, structured-output methods, and JSON response behavior against official documentation and the installed integration. Live model/account availability remains unverified.
- [x] Define provider operations for optional intent/claim extraction, drafting, review, and revision.
- [x] Build prompts containing the relevant facts and retrieved evidence, preserving the distinction between instructions and customer text.
- [x] Reuse the Stage 3 `evidence_context()` snapshot for generation, review, and revision rather than retrieving different evidence for each call.
- [x] Require drafts to identify material claims, supporting evidence, and proposed next steps.
- [x] Require reviews to return actionable issues, evidence, and required changes; reject inconsistent pass/fail outputs.
- [x] Use LangChain JSON-mode structured output with strict Pydantic raw validation, with a JSON binding fallback only for unsupported integration capability before any request.
- [x] Configure bounded retries and request timeouts; avoid overlapping hidden and application retry loops.
- [x] Record usage and latency when available, distinguishing extraction, drafting, review, revision, and provider retries.
- [x] Implement a scripted fake provider for offline tests and clearly labeled demonstrations.
- [x] Return explicit errors when credentials or API calls fail; never silently switch a live run to mock results.

Exit criteria:

- [x] Provider tests cover valid JSON, invalid schemas, timeouts, missing keys, and API failures without network access.
- [x] Simple routes do not require provider initialization or credentials.
- [x] Optional extraction cannot overwrite authoritative order facts.

Verification: All 148 offline tests pass (31 provider/configuration cases added); Ruff lint/format and Pyright pass. Official DeepSeek/LangChain documentation was checked, and the real `ChatDeepSeek` JSON-mode adapter was exercised with a fake completion client. Tests cover shared evidence snapshots, unverified extraction, malformed/truncated output, bounded retries, sanitized failures, usage, lazy credentials, and explicit mock/live previews. `RUN_PROVIDER_PREVIEW` defaults off; enabling it produces only an unreviewed draft. The scripted draft/review/revision sequence passes contract tests but does not establish real model quality. Details and reference links are in [providers.md](../../providers.md). No live API smoke test or LangGraph review-loop execution has occurred.

## Stage 6 — LangGraph workflow and selective reflection

Goal: Execute routing, evidence-grounded review, and bounded revision as an explicit state graph.

- [x] Build graph nodes for typed understanding/gathering fixture facts, retrieval, routing, direct/rules responses, clarification, drafting, validation, review, revision, human review, and finalization.
- [x] Use conditional edges for route selection and validation outcomes; keep business rules outside prompts.
- [x] Feed the initial reflective draft through basic validation and a semantic review against the retrieved evidence.
- [x] Check review criteria: factual support, policy completeness, answered customer needs, contradictory claims, and unauthorized promises.
- [x] Revise only from actionable review feedback with supporting evidence.
- [x] Re-run validation and review after each revision; a final revision cannot bypass review.
- [x] Track revisions separately from review calls and provider retries.
- [x] Enforce two revisions and three review calls at most; add a graph step guard high enough for the valid maximum path.
- [x] Escalate when review fails at the budget limit; return a technical failure when the provider cannot complete the workflow.
- [x] End clarification and human-review paths with explicit results. Persistent interrupts, checkpoints, and human inbox integrations are outside this version.
- [x] Never expose a rejected draft as an approved final answer.
- [x] Print route history, concise reasons, review/revision counts, and the final result from `main.py`.

Exit criteria:

- [x] A scripted reviewer catches a missed warranty/protection clause and a revised answer passes verification.
- [x] A persistently failing reviewer terminates with escalation at the configured limits.
- [x] A simple-path validation failure can enter reflection and still terminates within the same limits.
- [x] State and counters reset between independent script runs.

Verification: All 172 offline tests pass (24 graph cases added); Ruff lint/format and Pyright pass. Actual LangGraph runs cover all eight scenarios, success after revision, budgets of 0/1/2 revisions, the final allowed review, model passes conflicting with deterministic checks, simple-path promotion, provider errors/retries, fabricated feedback evidence, reused compiled graphs, graph guards, missing live credentials, and a draft changed after review. The complex mock run completes with one revision and two reviews. `main.py` defaults to graph execution; explicit route-only and draft-preview modes remain available. The scripted workflow proves control flow and contracts, not live model accuracy. Details are in [graph.md](../../graph.md). No live request, production record connector, or persistent human inbox is implemented or verified.

## Stage 7 — Verification and evaluation

Goal: Verify routing quality, evidence handling, termination, and the practical value of reflection.

- [x] Test all routes and relevant precedence combinations, including missing details together with authority limits.
- [x] Test return boundaries at day 30/31 and warranty boundaries at day 365/366 using fixed dates.
- [x] Test coverage filtering, policy exceptions, missing evidence, conflicting versions, and fabricated references.
- [x] Test attempted instruction overrides through typed routing and prompt boundaries; no claim of general live-model adversarial robustness.
- [x] Test unsupported claims and unauthorized proposed actions, including a scripted unsafe promise with valid citations.
- [x] Assert provider call counts for simple paths, successful review, revision success, and exhausted review.
- [x] Test malformed provider output, API failure, graph guard behavior, and rejected-draft handling.
- [x] Run `uv run ruff check .`, `uv run ruff format --check .`, Pyright, and `uv run pytest`.
- [x] Perform and separately record a bounded live DeepSeek smoke test using the configured environment key and fictional data.
- [x] Create a 12-case labeled synthetic set with three unreviewed/reviewed draft comparisons.
- [x] Record routing errors, escalation, latency and available token usage; provide pending human fields for missed entitlements and unsupported promises instead of fabricating ratings.
- [ ] Human quality assessment: awaiting a person's ratings in `evaluation/human-review.json`. Feedback was requested; no benefit conclusion has been made.

Exit criteria:

- [x] Automated checks pass without API credentials.
- [x] Live API validation status and outstanding human quality assessment are stated explicitly.
- [x] No claim of production accuracy or reflection benefit is made from scripted tests alone.

Verification: 183 offline tests pass; Ruff lint/format and Pyright pass. `evaluate.py` matches 12/12 synthetic labels and records three draft comparisons. A separate real `deepseek-chat` run completed with one revision, two reviews, zero retries, about 13.3 seconds and 21,419 reported tokens over four calls. Exact live metrics are in `reports/live-smoke.json`; synthetic results are in `reports/evaluation.md` and `.json`. Human judgment fields stay null/pending. [evaluation.md](../../evaluation.md) and [reports/verification.md](../../../reports/verification.md) explain limits and reproduction.

## Stage 8 — Demo and handoff

Goal: Make the project easy to run and understand.

- [x] Document setup with `uv sync --locked` and execution with `uv run main.py`.
- [x] Document selecting examples and route-only/mock/live execution through script variables.
- [x] Document environment-variable setup and `uv run --env-file .env main.py` for local credentials.
- [x] Demonstrate every route with its trigger, evidence references, and expected outcome.
- [x] Explain LangGraph orchestration, local RAG, and reflection as separate responsibilities.
- [x] Show a successful revision and an exhausted-review escalation.
- [x] Document fictional policy assumptions and the lack of production order/action integrations.
- [x] Record which checks were performed, what remains unverified, and how to reproduce the results.
- [x] Update this checklist to reflect completed work and remaining items.

Exit criteria:

- [x] Offline examples and the evaluation suite run through the documented scripts; uv sync verifies the locked environment.
- [x] DeepSeek credentials, model and endpoint use environment settings; no key is stored in a project artifact.
- [x] The documented behavior matches the graph and tested routes; debug modes and actual live behavior are distinguished.

Handoff: [demo.md](../../demo.md) covers all routes, successful revision, zero-budget escalation, and configuration. [STRUCTURE.md](../../STRUCTURE.md) maps actual files; the README links the scripts, reports and remaining limitations. `smoke_test.py` is separate from pytest and must be explicitly run for live requests. Parent project instructions are shared outside this repository; their all-checkboxes-complete structure-sync condition has not been reached because human assessment and the Git commit remain pending.

## Later extensions

These are outside the initial implementation and are not required to finish it.

- Semantic retrieval, embeddings, and a vector database if policy scale warrants them.
- Production order/policy connectors and access controls.
- LangGraph checkpoints and authenticated human-review resume flows.
- FastAPI or a frontend if an interactive interface is needed.
- Persistent audit storage, larger evaluations, and ongoing quality monitoring.

## Package organization — 2026-12-13

Requested refactor: group modules by responsibility while preserving script entry points and behavior.

- [x] Move shared settings/models to `core`, runners to `application`, policy retrieval to `rag`, support decisions to `support`, and LangGraph code to `workflow`; keep `providers`.
- [x] Centralize the project-root path and update source/test imports.
- [x] Synchronize the README, plan, and structure reference.
- [x] Verify tests, Ruff, Pyright, script execution, and the 12-case synthetic evaluation without live API calls.

Verification: 184 tests pass, including fixture resolution from a different working directory; Ruff lint/format and Pyright pass. `main.py` runs successfully and the synthetic evaluation matches 12/12 cases. No live API calls were made and historical reports were preserved. The checkout now resides at `Pattern-Reflection`; module groups and import paths are documented in [STRUCTURE.md](../../STRUCTURE.md).

## Remove runtime offline providers — 2026-12-13

- [x] Remove the shipped scripted provider and mock-mode selection; retain test doubles only in tests.
- [x] Make app reflection and evaluation use DeepSeek, preserving no-model deterministic paths.
- [x] Update tests and current documentation, and verify without live API calls.

Verification: all 184 tests, Ruff lint/format, and Pyright pass. The removed runtime provider cannot be imported, application code has no test-package imports, and missing credentials fail explicitly through DeepSeek. The tracking script still answers without a model. Tests use only injected doubles under `tests/fakes.py`. Evaluation now uses actual DeepSeek outputs over 11 cases, without predetermined reflective outcomes; it was not run against the API during this removal. Saved earlier evaluation reports are historical. No live API requests were made.
