> Historical version-one checklist, with retired-provider configuration and observations removed. Historical test counts remain as recorded. The pending research-agent stages are in [todo.md](todo.md).

# Implementation TODO

Follow [plan.md](plan-v1.md) for architecture and project structure. Work through the stages below in order, except where an independent task can proceed while gateway details are unavailable. Check an item only after the work is implemented and verified.

Current status: version 0.1.0 implementation and Stage 10 documentation/acceptance review are complete; 205 offline tests pass. Recorded Stage 9 results verify DeepSeek investigations and controlled replanning. OpenAI live access remains pending; its key/model were unconfigured during the recorded checks. `README.md` now covers startup, examples, contracts, extension steps, and limitations; `plan.md` records acceptance evidence. Live observations and earlier failures remain in `verification-results.json`. Checks did not modify `.env`, and DeepSeek remained the default at verification time. Optional extensions remain below.

## Stage 0 - Confirm the implementation baseline

- [x] Document the architecture and project structure in `docs/plan.md`.
- [x] Document detailed implementation stages in `docs/todo.md`.
- [x] Record the entry point as root-level `main.py`, run with `uv run python main.py`.
- [x] Record DeepSeek as the default route, with OpenAI available through the LLM Gateway.
- [x] Define the gateway as a local Python provider router with default selection in `.env`.
- [x] Map each provider to its API endpoint and provider-specific credential setting.
- [x] Verify configured DeepSeek model IDs and account access with live checks. OpenAI remains unconfigured and is tracked separately in Stage 9.

Completion condition: project decisions and local routing behavior are documented. Account access and model availability are verified separately in Stage 9; offline development can proceed without credentials.

## Stage 1 - Initialize the Python project

Dependencies: documented architecture from Stage 0; gateway access is not required.

- [x] Initialize a uv project for Python 3.12+ and record the selected version in `.python-version`.
- [x] Configure `pyproject.toml` to install the package from `src/plan_and_execute/`.
- [x] Add LangGraph, Pydantic, and pydantic-settings as runtime dependencies.
- [x] Add pytest and Ruff as development dependencies.
- [x] Create package directories and `__init__.py` files following `plan.md`.
- [x] Create a minimal root-level `main.py` with a guarded `main()` function.
- [x] Add `.gitignore` entries for `.env`, `.venv/`, caches, build output, and generated runtime files.
- [x] Generate `uv.lock` and verify the environment with `uv sync`.
- [x] Confirm the installed package imports successfully without modifying `sys.path`.

Completion condition: uv installs a reproducible environment and the starter script runs without invoking a model.

Verification completed at the Stage 1 milestone:

- `uv sync --locked --offline` succeeds using the downloaded dependency cache.
- `uv run python main.py` ran the Stage 1 placeholder without calling a model. Stage 7 replaces that placeholder with the investigation workflow.
- Importing `main.py` produces no startup output.
- The installed package, its subpackages, and runtime dependencies import from a temporary directory outside the repository.
- `ruff check .` and `ruff format --check .` pass. The local uv cache is explicitly excluded from Ruff discovery.

Verification used `--cache-dir .uv-cache` because the sandbox could not write to uv's default cache. This local cache is ignored and is not part of the application.

## Stage 2 - Implement settings and the gateway adapter

Dependencies: Stage 1. Implemented as local routing to OpenAI-compatible provider APIs; the user will supply provider keys and model choices later. Credentials are required for live verification, not offline development.

- [x] Implement validated settings in `config.py`.
- [x] Add langchain-openai for provider Chat Completions APIs, with explicit dependencies for imported SDK and message types. Live access is tracked in Stage 9.
- [x] Create `.env.example` with the variable names and placeholder values from `plan.md`.
- [x] Default `LLM_DEFAULT_ROUTE` to `deepseek`; allow only `deepseek` and `openai`.
- [x] Map routes to their provider API endpoints, provider-specific keys, and configured model IDs.
- [x] Require the selected provider's API key and model ID; allow unselected providers to remain unconfigured. DeepSeek defaults to `deepseek-chat`.
- [x] Validate provider configuration and positive timeout and budget values before client construction.
- [x] Centralize provider endpoint selection, credentials, model selection, and client construction in the local gateway module.
- [x] Expose one selected-route model interface for all future model-calling nodes.
- [x] Implement structured response validation and a bounded repair path for malformed responses.
- [x] Support a validated action-object path when native tool calling is unavailable.
- [x] Add bounded retries with backoff for transient failures and fail promptly for authentication or model configuration errors.
- [x] Ensure nested SDK and application retries cannot multiply beyond the intended retry limit.
- [x] Do not silently fall back to another model route.
- [x] Expose a replaceable model interface so offline tests can inject a fake client.
- [x] Avoid logging prompts, responses, or secrets; sanitize configuration and gateway exception messages.

Completion condition: offline checks prove route selection and error handling; the adapter is ready for an explicitly requested live gateway check.

Verification: 44 offline tests pass, including an in-process mock of the DeepSeek Chat Completions endpoint and provider-specific key and endpoint selection for the supported routes. Tests block socket connections and do not use local credentials. The adapter uses JSON-schema prompting and local validation with one repair attempt, without depending on provider-native structured output or tool calling. Model requests use the remaining monotonic runtime budget. Main-script graph integration remains in Stage 7, and live route checks remain in Stage 9.

## Stage 3 - Define contracts and mock scenarios

Dependencies: Stage 1. This stage can proceed independently of gateway access.

- [x] Define Pydantic models for orders, tracking events, policy excerpts, and structured tool errors.
- [x] Define plan steps with stable IDs, dependencies, required inputs, completion criteria, and status.
- [x] Define action proposals with an allowed tool name and validated arguments.
- [x] Define evidence records with stable IDs, the originating step, tool inputs, and results.
- [x] Define review decisions: continue, replan, finish, and clarify.
- [x] Define final responses with completion status, findings, recommended actions, evidence references, and unresolved questions.
- [x] Add `orders.json`, `tracking.json`, and `policies.json` under the package's `data/` directory.
- [x] Include an example order `#1042` with consistent shipment and policy references.
- [x] Create fixtures for delivery within the promised window, overdue delivery, delivered-but-missing, missing tracking, and unknown order ID.
- [x] Define explicit mock policies that support the expected recommendations.
- [x] Use an injectable clock or explicit scenario date for date-sensitive behavior.
- [x] Configure package data inclusion and load fixtures with package resources.

Completion condition: fixtures validate, relationships are consistent, and the expected evidence and policy outcome for each scenario are documented.

Verification: 75 offline tests pass, including contract boundaries, invalid actions and dependencies, request/result matching, citation checks, fixture references, fixed-clock behavior, immutable records, and resource loading outside the repository directory. `uv build --wheel --offline` succeeds; the wheel contains all four JSON resources and excludes `.env`. Scenario expectations are recorded in `scenarios.json` and the mock-scenario table in `plan.md`. Tool behavior and graph execution remain for subsequent stages.

## Stage 4 - Implement read-only tools

Dependencies: Stage 3.

- [x] Implement `get_order(order_id)` in `tools/orders.py`.
- [x] Implement `get_tracking(shipment_id)` in `tools/tracking.py`.
- [x] Implement `search_policy(topic_or_query)` in `tools/policies.py` with deterministic topic matching.
- [x] Return structured not-found and unavailable results instead of unhandled lookup errors.
- [x] Build an explicit tool allowlist and dispatch function in `tools/registry.py`.
- [x] Validate tool names and arguments before dispatch; reject unsupported actions.
- [x] Give each result a stable evidence reference and preserve its source identifiers.
- [x] Ensure tool calls do not mutate fixtures or perform external actions.
- [x] Treat retrieved text as evidence rather than instructions to the agent.

Completion condition: tools return reproducible results for the defined fixtures, and invalid calls cannot reach an implementation.

Verification: 111 offline tests pass. Tool tests cover all five fixture paths, argument validation, unavailable tracking, topic and phrase matching, stable ranking and policy sources, untrusted policy text, rejection before execution, evidence serialization, sanitized handler failures, wrong-record results, unchanged fixtures, and use outside the project directory. Ruff lint and format checks pass. Callers supply unique evidence IDs per run. Rejected calls raise `ToolDispatchError` with a structured error; valid calls return evidence with a typed success or failure result. No model or external-service requests were made.

## Stage 5 - Implement state, prompts, and workflow nodes

Dependencies: Stages 2 through 4. A fake client can be used before live gateway verification.

- [x] Define typed graph state in `agent/state.py` using the fields in `plan.md`.
- [x] Use append reducers for evidence and history only; replace the active plan explicitly.
- [x] Add prompts for planning, action selection, review, replanning, and final response generation.
- [x] Inject the same selected-route gateway into every model-calling node and share one investigation deadline.
- [x] Keep prompts focused on relevant evidence and the current plan; do not accumulate an unbounded transcript.
- [x] Implement the planner to produce a validated plan or identify missing required input.
- [x] Check unique step IDs, valid acyclic dependencies, minimum completion-criteria detail, and evidence-based completion through review.
- [x] Implement the executor to select a ready step and resolve inputs from existing evidence.
- [x] Validate a single action proposal and execute at most one tool call per executor invocation.
- [x] Record results and update step status based on completion criteria.
- [x] Implement the reviewer to choose the next workflow action after each result.
- [x] Implement the replanner to preserve completed work, update pending steps, and record the revision reason.
- [x] Detect repeated ineffective actions or unchanged failing plans and stop or request clarification.
- [x] Implement the responder to separate evidence-backed facts, recommendations, and unresolved questions.
- [x] Validate final evidence references against recorded results.
- [x] Instruct nodes to recommend external actions, reject common execution claims with a conservative text guard, and fall back to recorded facts for rejected output. No external-action tools exist; the guard is not a general semantic verifier.

Completion condition: individual nodes produce validated state updates using a fake model, including a delivered-but-missing plan revision.

Verification: 146 offline tests pass. Node tests use a scripted fake model and exercise delivered-but-missing replanning, completed-step and evidence preservation, missing/ambiguous orders, grounded lookup arguments, one-call execution, completion review, dependency checks, repeated actions, no-op revisions, citation and policy-evidence checks, common unsupported action claims, model failures, bounded context, shared routes/deadlines, and model-free fallbacks. Ruff checks pass. No live model calls were made. Graph compilation, central call/revision budgets, recursion guards, and graph termination routing remain in Stage 6.

## Stage 6 - Wire the graph and enforce termination

Dependencies: Stage 5.

- [x] Build and compile the LangGraph workflow in `agent/graph.py`.
- [x] Connect planner, executor, reviewer, replanner, and responder using the routes in `plan.md`.
- [x] Route missing required input directly to a clarification response.
- [x] Route tool failures to review when recovery is possible.
- [x] Route unrecoverable failures to a controlled incomplete response, or failed response when no evidence exists.
- [x] Enforce tool-call and plan-revision limits before exceeding them.
- [x] Check the overall runtime deadline before every node, retry, and tool dispatch.
- [x] Limit each model request and retry delay by the remaining runtime budget.
- [x] Set an appropriate LangGraph recursion limit as a secondary guard and handle limit errors.
- [x] Preserve collected evidence when terminating early.
- [x] Provide a deterministic response fallback when model generation fails or the deadline leaves no time for another call.
- [x] Ensure the fallback does not require an additional model request after budget exhaustion.

Completion condition: complete, clarification, failed, and budget-exhausted runs all terminate predictably with a useful result.

Verification at the Stage 6 milestone: 173 offline tests pass. Compiled-graph checks cover all five scenarios, tracking-failure recovery, preserved revisions, no-progress stops, missing-input clarification without model calls, exact tool-budget completion, tool/revision admission limits, disabled replanning, runtime before and after nodes, late-tool evidence preservation, deadline-bounded gateway retries, recursion termination, and sanitized graph/handler/model failures. The runner retains the last emitted state and uses a deterministic fallback after terminal failures. Direct graph callers' runtime deadlines are capped. Ruff checks pass. No live model calls were made. Stage 7 integrates this runner into `main.py`.

## Stage 7 - Complete the main.py startup flow

Dependencies: Stage 6.

- [x] Define a clearly editable example request near the top of `main.py`.
- [x] Load settings and create the gateway in `main()`; delegate graph construction and state initialization to the runner.
- [x] Invoke the workflow and print plan progress, executed tools, revision reasons, and the final response.
- [x] Show evidence references and unresolved questions in the final output.
- [x] Report configuration failures clearly before any model request.
- [x] Keep business logic in the package rather than expanding the startup script.
- [x] Keep startup guarded by `if __name__ == "__main__":`.
- [x] Verify that importing `main.py` does not run an investigation.
- [x] Verify the intended startup command: `uv run python main.py`.
- [x] Select models through `.env`; do not introduce argument parsing, a console entry point, or a CLI framework.

Completion condition: the root script runs the full investigation with an injected fake client and is ready to run against the configured gateway.

Verification: 190 offline tests pass. Startup checks exercise all scenarios, default and alternate provider routing, `.env` location independent of working directory, progress/revision deduplication, citations and source mappings, incomplete/failed exits, configuration errors before client creation, sanitized failures, import safety, and the guarded script entry point. A fake chat client exercises the actual gateway adapter through the full script. The uv command is checked with an explicitly blank key to prove it fails before model use. Progress callbacks run outside graph error handling, and streams close when observation ends. Ruff checks pass. No live provider requests were made; those remain in Stage 9.

## Stage 8 - Verify behavior offline

Dependencies: Stages 2 through 7. Add meaningful tests alongside implementation, then complete this stage as the integration checkpoint.

- [x] Create reusable fake model responses and a fixed clock in `tests/conftest.py`.
- [x] Test default DeepSeek selection and explicit OpenAI configuration.
- [x] Test missing selected-route configuration and invalid settings without network calls.
- [x] Test tool lookup, policy matching, missing records, and argument validation.
- [x] Test a normal investigation through final evidence-backed output.
- [x] Test delivered-but-missing evidence causing revision of an initial delayed-delivery plan.
- [x] Test a request without an order ID producing clarification rather than an invented lookup.
- [x] Test unknown orders and missing tracking producing honest incomplete outcomes when appropriate.
- [x] Test rejection of fabricated evidence references and unsupported tool actions.
- [x] Test malformed model output, transient gateway failures, and non-retryable failures.
- [x] Test repeated ineffective actions, tool-call limits, revision limits, and runtime exhaustion.
- [x] Verify termination paths preserve partial evidence and avoid further paid calls after exhaustion.
- [x] Verify packaged fixture lookup does not depend on the working directory.
- [x] Verify the offline test suite cannot accidentally call a live gateway.
- [x] Run `uv run pytest`.
- [x] Run `uv run ruff check .` and `uv run ruff format --check .`.

Completion condition: offline behavior and failure-path tests pass, and lint and format checks pass.

Verification: 205 tests pass after the live-discovered fixes. Added regressions for reasoning-only plan steps causing repeated tool calls, safe denials of external actions versus affirmative claims in separate clauses, and actionable schema-repair feedback that omits invalid input values. Ruff checks pass. The current wheel builds offline, includes fixture JSON and runtime modules, excludes `.env`, and loads fixtures/tools from outside the repository. Offline tests block sockets and isolate provider variables; the subprocess startup check overrides the selected key with an empty value. Live verification is an explicit separate script outside test discovery.

## Stage 9 - Verify configured live model routes

Dependencies: Stages 0, 7, and 8, available provider credentials, and an explicit request to run live checks. Offline development does not depend on this stage.

- [x] Run a small DeepSeek check and verify that the local router uses the DeepSeek API endpoint, key, and configured model ID.
- [x] Run the default order investigation with DeepSeek and inspect the plan, tool results, and final evidence references.
- [ ] Run the OpenAI live check after configuring `OPENAI_API_KEY` and `LLM_OPENAI_MODEL`; currently marked unconfigured and not contacted.
- [x] Exercise the delivered-but-missing scenario and inspect whether the observed evidence changes the investigation appropriately.
- [x] Record route compatibility, any structured-output fallback, and observed limitations without including credentials or sensitive payloads.
- [x] Record latency and token usage when reported by the provider; do not invent missing metrics.
- [x] Confirm that the local default route remains `deepseek`; provider checks never edit `.env`.

Completion condition: configured routes have observed live results. Mark unavailable or untested routes explicitly rather than claiming full live compatibility.

Observed live results on December 8, 2026:

| Check | Model | Result | Latency | Reported tokens |
| --- | --- | --- | --- | --- |
| DeepSeek structured action | `deepseek-chat` | Passed | 1.140 s | 690 |
| DeepSeek overdue order `1042` | `deepseek-chat` | Complete, 3 tool calls | 9.999 s | 13,509 |
| DeepSeek delivered-but-missing `1043` | `deepseek-chat` | Complete, 3 tool calls, 1 schema repair | 13.545 s | 16,492 |
| Controlled live replanning for `1043` | `deepseek-chat` | Complete, 3 tool calls, 1 revision, 1 schema repair | 14.238 s | 15,318 |
| OpenAI | Unconfigured | Not tested | Not available | Not available |

These are single observations, not performance benchmarks. Totals include only reported usage; attempts without usage remain explicit in the report. The controlled replanning probe seeds only a delay-oriented initial plan, clearly marked in the report. Executor, reviewer, replanner, and responder calls use the live DeepSeek model. It preserves completed order/tracking steps and replaces the overdue-policy step with a delivered-but-missing lookup. The two ordinary live investigations use model-generated initial plans and needed no revision.

Initial live runs exposed redundant analysis-only plan steps and false-positive action-claim rejection. A later run also exposed insufficient generic repair guidance. The implementation now constrains plans to tool work, ends collection after a completed policy review with order/tracking evidence, distinguishes denials and recommendations from affirmative claims, and supplies sanitized validation paths to the one allowed repair attempt. Regression tests and successful live reruns verify these changes. `verification-results.json` retains earlier failed observations, latest results, token usage, and validation diagnostics without credentials, headers, raw provider error bodies, or private reasoning.

## Stage 10 - Finish documentation and review version one

Dependencies: Stage 8; document the actual status of Stage 9.

- [x] Write `README.md` with prerequisites, `uv sync`, `.env` setup, and `uv run python main.py`.
- [x] Explain how to edit the request in `main.py` and switch the model route in `.env`.
- [x] Include one normal investigation and one replanning example, clearly identifying mock data and the declared initial-plan seed used in the controlled probe.
- [x] Explain the planner, executor, reviewer, and replanner responsibilities.
- [x] Document tool contracts, fixture scenarios, limits, failure behavior, and how to add a tool or scenario.
- [x] Document provider compatibility assumptions and distinguish offline routing, live smoke checks, and full live workflow coverage.
- [x] Check the implementation against the acceptance criteria in `plan.md` and record a criterion-by-criterion evidence table.
- [x] Update both planning documents to match the final implementation and recorded verification scope.
- [x] Record remaining limitations and unresolved work; keep the OpenAI live-check item and optional backlog unchecked.

Completion condition: someone can configure and run the project using the README, and its documented capabilities match the verified implementation.

Verification: Stage 10 reran all 205 offline tests and Ruff checks successfully. The final README includes an overdue-order example and a controlled live replanning example drawn from the existing synthetic-data report, source/input/result contracts, extension procedures, exit codes, and a consolidated limitations table. The acceptance review in `plan.md` maps every criterion to tests or recorded observations and identifies semantic-validation, cooperative-timeout, and provider-coverage boundaries. Stale scaffolding descriptions were updated. Documentation links and example identifiers were checked against current files and report data. This stage made no new live provider requests and did not edit `.env`.

## Backlog after version one

These items are optional extensions and do not block the initial project.

- [ ] Compare the explicit workflow with a `create_agent` baseline using the same tools, scenarios, and model route.
- [ ] Compare scenario success, evidence quality, tool calls, model calls, latency, and reported usage.
- [ ] Add persistent checkpoints and resumable investigations.
- [ ] Add multi-turn clarification.
- [ ] Add a web interface if needed.
- [ ] Replace mock records with authenticated read-only service integrations.
- [ ] Add approval pauses before implementing refunds or outbound customer messages.
