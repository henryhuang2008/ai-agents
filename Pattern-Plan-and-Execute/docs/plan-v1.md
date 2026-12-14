> Historical version-one design, with retired-provider configuration and observations removed. Historical test counts remain as recorded. The new research-agent proposal is in [plan.md](plan.md).

# Plan-and-Execute Customer Support Agent

## What is Plan-and-Execute?

Plan-and-Execute is an agent architecture that separates deciding what work is needed from carrying it out. The agent creates an explicit, structured plan, executes steps using allowed tools, and reviews the evidence to decide whether to continue, revise the remaining work, ask for clarification, or answer.

The main responsibilities are:

1. **Planner:** turns the request into steps with stable IDs, dependencies, required inputs, and completion criteria.
2. **Executor:** performs one validated tool action for the current step and records its result as evidence.
3. **Reviewer and replanner:** assess progress against the completion criteria and update pending work when new facts change the investigation. Completed work and its evidence are preserved.
4. **Responder:** produces a final answer grounded in the recorded evidence, including unresolved questions when the investigation is incomplete.

For example, investigating an undelivered order can start with order lookup, tracking lookup, and policy retrieval. If tracking reports delivery while the customer reports no receipt, a routine delay investigation may need to change to a missing-package investigation. The revised plan reuses the order and tracking evidence and changes the pending policy lookup.

This is an architecture pattern that can be implemented in plain Python or with a workflow framework. This project uses LangGraph to manage state and routing, with a local Python gateway selecting the configured LLM provider.

## Why use it for this project?

The support investigation combines dependent lookups and decisions that can change as evidence arrives. An explicit plan makes that process easier to inspect and control:

- **Coordinate dependent steps:** tracking needs a shipment ID from the order record, and policy selection needs the observed shipment status and delivery dates.
- **Adapt to new facts:** a delivered scan or unavailable tracking can change the remaining work without repeating completed lookups.
- **Make progress reviewable:** the plan, step statuses, tool results, revision reasons, and citations show how the agent reached its recommendation.
- **Control execution:** validated tool arguments, evidence checks, and call, revision, and runtime limits provide application-level boundaries around model decisions.
- **Test the behavior:** fixed scenarios and injectable models let us verify normal investigations, replanning, missing information, and termination paths before relying on live responses.

A typical `create_agent` workflow chooses its next tool after each result. Our implementation also stores and manages the plan explicitly, so application code can check dependencies, preserve completed steps, and record revisions. LangChain's `create_agent` itself uses LangGraph; the framework choice alone does not determine the agent pattern.

The additional planning and review calls add latency, token usage, and implementation complexity. Plan-and-Execute does not automatically produce better answers. A single lookup may need only a Python function or a simpler agent loop; this project uses the explicit pattern to learn and verify a multi-step investigation with changing evidence.

## Objective

Build a Python agent, started with a root-level `main.py` script, that investigates an order delivery problem, gathers supporting evidence, and recommends a resolution. Use uv to manage the project, LangGraph to orchestrate an explicit Plan-and-Execute workflow, and a local Python LLM gateway to route directly to DeepSeek and OpenAI. DeepSeek is the default model route.

The first version uses local mock data and read-only tools. It produces a response for review; sending customer messages and issuing refunds are outside this version's scope.

Example request:

> Order #1042 hasn't arrived. Investigate and recommend what to do.

## Technology choices

| Component              | Choice            | Purpose                                                                |
| ---------------------- | ----------------- | ---------------------------------------------------------------------- |
| Runtime                | Python 3.12+      | Application and tool implementation                                    |
| Project management     | uv                | Environment, dependencies, lockfile, and commands                      |
| Workflow               | LangGraph         | Explicit state, conditional routing, and replanning                    |
| Validation             | Pydantic          | Settings, plans, actions, tool results, and responses                  |
| Provider clients       | langchain-openai  | Access provider Chat Completions APIs through the local routing module |
| Settings               | pydantic-settings | Load validated environment configuration                               |
| Tests                  | pytest            | Workflow, tool, configuration, and failure scenarios                   |
| Formatting and linting | Ruff              | Consistent code and basic static checks                                |
| Mock storage           | JSON fixtures     | Reproducible orders, tracking events, and policies                     |

Plan-and-Execute is the architecture pattern, not a LangGraph feature that is enabled automatically. We will implement explicit planning, tool execution, and plan revision in graph nodes. LangChain's `create_agent` is not required for this workflow.

## Version-one scope

- Read a customer request from a clearly editable variable in `main.py`.
- Create and display a structured plan.
- Execute one allowed tool call at a time and record its result.
- Review progress and revise the remaining plan when new evidence requires it.
- Produce a final response with evidence references and a recommended action.
- Ask for missing information or report insufficient evidence instead of inventing a result.
- Support both configured model routes through the gateway.
- Stop predictably when a step, revision, or time limit is reached.

A web UI, live commerce integrations, persistent conversation history, refunds, and outbound messages can be added after the script-based workflow is validated.

## Starting the project

Run the application from the project root:

```powershell
uv run python main.py
```

Keep `main.py` small: define the example customer request, load settings, build the graph, initialize its state, run the investigation, and print progress and the final response. Put startup logic in a `main()` function guarded by `if __name__ == "__main__":` so importing the script does not start an investigation.

Stage 7 implements that startup flow. `main()` loads `.env` next to the script, validates settings and mock fixtures, creates the selected gateway, and delegates graph construction and state initialization to `run_investigation()`. `ProgressPrinter` and `print_final_response()` in `reporting.py` render plans, status changes, tool calls, revision reasons, citations, sources, unresolved questions, and counts. No argument parser or console command is installed. Configuration failures occur before client construction; unexpected startup/output failures use sanitized messages. Exit codes are 0 for complete/clarification, 1 for incomplete/failed, 2 for startup/configuration failure, and 130 for interruption.

Edit the request variable in `main.py` to change the investigation. Select the model route through `LLM_DEFAULT_ROUTE` in `.env`; it defaults to `deepseek` and can be set to `openai`. No command-line argument parser or installed console command is needed.

## LLM Gateway configuration

The gateway is a local Python module, `llm/gateway.py`, that selects a provider and calls its API directly. Set the default provider, provider-specific API keys, and model IDs in `.env`. Provider API URLs are defined in the module. No separate gateway service or shared gateway credentials are required. Keep routing and client creation in this module so graph nodes do not depend on provider-specific details.

Use logical route names `deepseek` and `openai`. Each selects its provider API URL, API key, and configured model ID. API base URLs are `https://api.deepseek.com/v1` and `https://api.openai.com/v1`, respectively.

Proposed environment variables:

```dotenv
LLM_DEFAULT_ROUTE=deepseek
LLM_DEEPSEEK_MODEL=deepseek-chat
DEEPSEEK_API_KEY=
OPENAI_API_KEY=
LLM_OPENAI_MODEL=
LLM_REQUEST_TIMEOUT_SECONDS=60
LLM_MAX_RETRIES=2
AGENT_MAX_TOOL_CALLS=12
AGENT_MAX_PLAN_REVISIONS=3
AGENT_MAX_RUNTIME_SECONDS=180
```

These limits are initial defaults to tune during evaluation. The runtime deadline must also constrain individual requests and retries.

- Run DeepSeek by default; select OpenAI by changing `LLM_DEFAULT_ROUTE` in `.env`.
- Use the same selected route for planning, execution decisions, review, and response generation initially.
- Validate the selected route, its API key, and its model identifier before starting the workflow. Unselected providers can remain unconfigured.
- Do not silently switch routes after a failure. Report the problem clearly.
- Retry only transient failures with bounded backoff; do not retry invalid credentials or invalid model identifiers.
- Commit `.env.example` with placeholders and ignore `.env`. Never log credentials.

Provider clients use OpenAI-compatible Chat Completions. Verify configured model IDs and actual account access during live checks after the user supplies credentials. A route without native structured output uses JSON output plus Pydantic validation and a bounded repair attempt. A route without tool calling produces a validated action object for deterministic dispatch.

Provider routing is verified offline with fake responses and in-process HTTP transport. Stage 9 additionally verifies configured DeepSeek access. OpenAI remains unconfigured and untested live. The adapter uses JSON-schema prompting and local Pydantic validation with one repair attempt that reports validation paths without input values. SDK retries are disabled, and the generation owns a shared bounded retry budget. `StructuredModel` lets nodes use the real adapter or a fake model.

## Proposed experiment: models by role

Use a strong reasoning model to create the initial plan, then a fast, inexpensive model to select actions for individual steps. This can concentrate reasoning capability on planning while reducing repeated execution-call cost. Actual tool execution remains ordinary Python: the executor's model selects a validated action, while `get_order`, `get_tracking`, and `search_policy` do not incur model costs themselves.

Create the initial plan once per investigation and reuse it across steps. Keep replanning available when evidence changes the premise; a delivered scan may require the stronger model to revise a delay investigation. Model price alone does not establish reasoning quality, reliability, or speed.

### Recommended first experiment

Change only the executor model first. Keep DeepSeek for the other roles so the comparison isolates the effect of a faster executor.

| Role      | First experiment                  | Possible later policy                                             |
| --------- | --------------------------------- | ----------------------------------------------------------------- |
| Planner   | Existing DeepSeek baseline        | Strong reasoning model selected through evaluation                |
| Executor  | Configured fast model candidate | Fast, inexpensive model with reliable structured actions          |
| Reviewer  | DeepSeek                          | Reliable model; consider stronger review for conflicting evidence |
| Replanner | DeepSeek                          | Same strong model as the planner, called when revision is needed  |
| Responder | DeepSeek                          | Less expensive model if citation and answer quality hold          |

An OpenAI planning model would require its provider key and model ID to be configured and verified first. More complex reviewer escalation is a later experiment, after the executor-only split is measured.

### Required implementation changes

This is a proposal; version one currently shares one selected model across all nodes. Role-specific routing is not implemented yet.

1. Retain `LLM_DEFAULT_ROUTE=deepseek` as the fallback and add optional role overrides such as `LLM_PLANNER_ROUTE`, `LLM_EXECUTOR_ROUTE`, `LLM_REVIEWER_ROUTE`, `LLM_REPLANNER_ROUTE`, and `LLM_RESPONDER_ROUTE`. These proposed variables are not current settings.
2. Validate the model ID and provider key for every route used by a role. Build reusable gateway instances for those routes, keeping credentials and provider URLs in the existing local gateway layer.
3. Update `build_nodes()` and its shared context to bind the appropriate model to each role. Replace the current single-route guard with a check against that node's configured role route; retain protection against unintended provider changes.
4. Record role-to-model assignments in investigation state and progress/usage reporting. Preserve shared evidence, completed steps, the investigation-wide deadline, validation, retry bounds, and tool/revision limits across model changes.
5. Keep the existing all-DeepSeek behavior when no overrides are set. Test role selection, fallback configuration, missing credentials, and execution/replanning boundaries with distinct fake models before live comparison.

### Evaluation and adoption

Compare the executor-only split against the all-DeepSeek baseline using the same requests, fixtures, prompts, and limits. Include normal investigations, unavailable tracking, unknown orders, clarification, and the controlled delivered-but-missing replan. Measure scenario success, grounded arguments, citations, preserved completed work, model/tool calls, revisions, total latency, and reported input/output token usage by role.

Estimate monetary cost only from reported usage and verified provider/model pricing. Include planner, reviewer, replanner, responder, retries, and repairs in the total. Our usual three-tool investigation may offer modest savings, and a more expensive planner may add cost without improving its simple plan.

Adopt the split only if tested behavior and evidence quality hold while measured cost or latency improves. Then evaluate a stronger planner/replanner or a cheaper responder as separate changes. Do not assume that a higher-priced planner or a lower-priced executor automatically improves the complete workflow.

## Workflow

```mermaid
flowchart TD
    A[Investigation request and configuration] --> P[Planner]
    P --> E[Executor]
    E --> R[Review]
    E -->|No runnable work; revision needed| RP
    R -->|Continue current plan| E
    R -->|Revise remaining steps| RP[Replanner]
    RP --> E
    R -->|Enough evidence or clarification needed| F[Final response]
    P -->|Missing required input| F
    RP -->|No viable next step| F
    E -->|Limit reached or unrecoverable failure| F
    F --> Z[Print cited result from main.py]
```

Every model-calling node validates its output. Invalid output gets a bounded repair attempt, then a controlled failure. Check budgets before every node and tool call. Budget exhaustion routes to a partial response with the unresolved work stated explicitly.

### Compiled graph and limits

Stage 6 implements `build_graph()`, `ExecutionLimits`, and `run_investigation()` in `agent/graph.py`. The compiled graph connects the five nodes with conditional routing. Missing input routes to clarification; expected lookup failures go through review for clarification or replanning; unrecoverable failures route to a deterministic response.

`ExecutionLimits.from_settings()` reads the configured tool-call, revision, and runtime budgets without retaining credentials. Guards check the deadline before and after every node and check operation-specific limits before another executor or replanner model request. The executor also checks the deadline immediately before tool dispatch. Model request timeouts and retry delays use the shared remaining deadline. Direct graph callers cannot extend the configured runtime by supplying a longer deadline.

The secondary recursion bound is `2 * max_tool_calls + 3 * max_plan_revisions + 8`. Zero revisions disables replanning. A run using exactly its tool budget can still finish review and answer without another tool call; limits block work that would exceed the applicable operation count. Once a limit blocks work, fallback does not request another model response.

The runner consumes emitted state snapshots and preserves the latest evidence and plan history if LangGraph raises `GraphRecursionError` or the graph fails unexpectedly. It returns sanitized errors and a deterministic incomplete response when evidence exists, or a failed response when none exists. Late tool results are retained as evidence, but do not trigger another model call after the deadline. Deadline enforcement controls admission and completion; injected synchronous clients still need to honor their timeouts.

Use the runner for initialization and state-preserving error handling. Raw compiled-graph `invoke()` or `stream()` callers handle graph exceptions themselves. The root `main.py` now calls the runner with a progress observer. `stream_investigation()` yields snapshots, including terminal fallbacks; `run_investigation(..., on_update=...)` observes them outside graph error handling and closes the stream if observation stops. Callbacks treat snapshots as read-only.

### Planner

Create a structured plan from the request and available tools. Give steps stable identifiers, a purpose, required inputs, and completion criteria. Steps may depend on outputs from earlier steps; do not invent shipment identifiers or customer details to fill those dependencies.

### Executor

Select the next pending step and resolve its inputs from recorded evidence. Let the model propose one action for that step, validate the tool name and arguments, and dispatch it through an allowlist. Record the result and mark the step complete only when its completion criteria are satisfied.

The executor does not contain an unrestricted nested agent loop. Each invocation performs at most one tool call, then returns control to review.

Live verification exposed plans containing extra reasoning-only steps after collection. Planner instructions now restrict steps to tool-backed work. After the applicable policy step is completed with order and tracking evidence available, review finishes collection and marks remaining redundant pending work skipped. The responder performs the remaining interpretation and answer writing rather than triggering a duplicate policy call.

### Review and replanning

After each tool result, decide whether to continue, revise the remaining plan, finish, or request clarification. Replanning preserves completed steps and their evidence, and records why the pending steps changed. An unchanged plan that repeatedly fails must terminate rather than loop indefinitely.

For example, a plan that starts as a delayed-delivery investigation may change to a missing-package investigation after tracking reports that the package was delivered.

### Final response

Return the observed shipment status, the relevant policy, a recommended next action, and references to the evidence used. Distinguish recorded facts from assumptions and recommendations. If the investigation is incomplete, state what is missing. Do not claim that a refund was issued or a message was sent.

## State and data contracts

Use typed LangGraph state and Pydantic models at boundaries. Keep the application state serializable.

Immutable Pydantic contracts in `models.py` cover tool actions, typed results, evidence, planning outcomes, step reviews, revisions, workflow errors, and cited responses. Plans validate unique IDs, acyclic dependencies, and completion-criteria detail. Evidence checks that returned order or shipment data matches its request. The responder calls `validate_evidence()` against recorded evidence and requires policy citations on recommendations. Semantic interpretation of the evidence remains model-assisted; citation checks alone do not prove the text is true.

| State field           | Purpose                                                                            |
| --------------------- | ---------------------------------------------------------------------------------- |
| `request`             | Original user request                                                              |
| `model_route`         | Selected logical gateway route                                                     |
| `plan`                | Current structured steps, statuses, and dependencies                               |
| `plan_history`        | Previous revisions and revision reasons                                            |
| `current_step_id`     | Step currently being executed                                                      |
| `tool_results`        | Append-only tool calls and validated results with evidence IDs                     |
| `review_decision`     | Continue, replan, finish, or clarify                                               |
| `tool_call_count`     | Enforce the tool-call budget                                                       |
| `plan_revision_count` | Enforce the replanning budget                                                      |
| `deadline`            | Enforce the overall runtime budget                                                 |
| `errors`              | Structured failures and recovery attempts                                          |
| `stop_reason`         | Controlled termination signal consumed by graph routing and deterministic fallback |
| `final_response`      | Structured answer, evidence references, and completion status                      |

Initial execution is sequential. Use append reducers only for history and result collections; replace the current plan explicitly to avoid duplicating steps. Keep model context bounded by sending the current plan and relevant evidence rather than an ever-growing transcript. In-memory state is sufficient for the initial script; persistent checkpoints are a later enhancement.

Stage 5 implements `AgentState`, `initial_state()`, role prompts, and `build_nodes()` with five independently callable nodes. One injected model and fixture snapshot are shared throughout a run. A single monotonic deadline is passed to every model request. Prompts carry at most twelve evidence records, retaining the latest successful order, tracking, and policy evidence, and stop at a 48,000-character context cap. Full evidence and revision history stay in state rather than being replayed into each prompt.

The executor resolves permitted IDs from the request and existing order evidence, invokes at most one tool, and marks a successful step running. `StepReview` must confirm its completion criteria before it becomes completed. Failed lookups cannot complete a step. Replanning preserves completed steps exactly and archives both plans with the revision reason. Identical repeated actions on the fixed snapshot and unchanged replans produce a controlled stop.

The responder checks citations, policy-backed recommendations, and evidence sufficiency for complete answers. Its conservative action-claim guard distinguishes denials and recommendations from affirmative execution claims, with independent clauses checked separately. Ambiguous wording can still be rejected, and it is not a general semantic verifier. Invalid output, model failure, timeout, and clarification can render typed evidence without another model call. Stage 6 provides graph routing and limits; Stage 7 connects startup and reporting; Stages 8 and 9 add offline integration review and live observations.

## Read-only tools and fixtures

| Tool            | Input          | Output                                                                 |
| --------------- | -------------- | ---------------------------------------------------------------------- |
| `get_order`     | Order ID       | Order status, promised delivery date, shipment ID, and purchased items |
| `get_tracking`  | Shipment ID    | Carrier status, event history, and delivery details                    |
| `search_policy` | Topic or query | Matching policy excerpts and stable source IDs                         |

Implement policy lookup with deterministic topic matching first. A vector database is unnecessary for the small fixture set.

Stage 4 implements all three tools against the packaged snapshot. `dispatch_tool()` in `tools/registry.py` validates an `ActionProposal` and a caller-supplied evidence ID, invokes one allowlisted handler, and returns an `EvidenceRecord`. The caller must supply stable IDs that are unique within its run. Successful lookups preserve order/tracking source identifiers or the policies' original source IDs. Valid lookup failures also have evidence records, with no invented record sources. Invalid calls raise `ToolDispatchError` carrying a structured error before any handler runs. Unexpected handler or result-contract failures become sanitized `tool_execution_failed` results.

Policy retrieval normalizes case and punctuation and ranks exact topics, exact keywords, then contained phrases, using policy IDs to break ties. It returns all matching excerpts and leaves applicability decisions to workflow review. Tools do not interpret policy text as instructions or mutate fixture data. All five scenarios are verified offline through the compiled graph and main-script startup with a fake model.

Return structured errors such as `order_not_found`, `tracking_unavailable`, and `policy_not_found`. Treat tool content as data, not instructions. Use a fixed scenario clock where dates affect the result, so tests remain reproducible.

Fixture scenarios should include a shipment still within its delivery window, an overdue shipment, a package marked delivered but reported missing, missing tracking information, and an unknown order ID. Keep recommended actions grounded in the fixture policies rather than hard-coded business assumptions.

### Mock scenarios

All records and policies below are synthetic. `scenarios.json` fixes the domain clock at `2026-12-08T09:00:00+08:00` and stores expected statuses, policy IDs, errors, and recommendations. The clock is separate from the monotonic deadline used to limit model runtime.

| Scenario                      | Expected evidence                                                                            | Policy                     | Expected outcome                                                                                    |
| ----------------------------- | -------------------------------------------------------------------------------------------- | -------------------------- | --------------------------------------------------------------------------------------------------- |
| Within window: `1041`         | Promised December 10; shipment `MOCK-1041` remains in transit                                | `POL-WITHIN-WINDOW`        | Complete recommendation to monitor through the promised date                                        |
| Overdue: `1042`               | Promised December 6; latest `MOCK-1042` scan is December 5, still in transit                 | `POL-OVERDUE`              | Complete recommendation for an overdue-delivery investigation through support                       |
| Delivered but missing: `1043` | `MOCK-1043` was marked delivered at the front door on December 7; request reports no receipt | `POL-DELIVERED-MISSING`    | Distinguish carrier status from receipt; check location and recommend missing-package investigation |
| Missing tracking: `1044`      | Shipment `MOCK-1044` has an unavailable marker and no scan history                           | `POL-TRACKING-UNAVAILABLE` | Incomplete result identifying the need for verified carrier details                                 |
| Unknown order: `9999`         | No matching order record                                                                     | `POL-ORDER-NOT-FOUND`      | Clarification asking for a verified order identifier                                                |

For the delivered-but-missing case, revise a routine delayed-shipment plan when the delivery scan invalidates that plan's premise. A planner that already anticipates the missing-package path does not need an artificial revision merely to satisfy the scenario.

Each policy has a stable `mock:` source ID. Order `1042` is the startup example. The loader in `data/fixtures.py` reads fresh package resources and validates records, references, scenario expectations, and timestamps. Read-only tools, validated dispatch, agent nodes, and compiled graph routing are implemented and verified offline. No scenario claims that a refund, customer message, or carrier investigation has already been performed.

## Project structure

The current project uses a root-level `main.py` and an installed `src/plan_and_execute` package. The tree below lists the implemented files and their responsibilities. `.env` is a local, ignored configuration file created from `.env.example`; its contents are not part of the documentation.

```text
Plan-and-Execute/
|-- .env                           # Local provider keys, default model route, and limits (ignored)
|-- .env.example                   # Shareable environment template without credentials
|-- .gitignore                     # Environment, cache, and generated-output exclusions
|-- .python-version                # Python 3.12 selection for uv
|-- pyproject.toml                 # Dependencies, packaging, pytest, and Ruff configuration
|-- uv.lock                        # Resolved dependency versions
|-- README.md                      # Setup, usage, examples, extension guide, and limitations
|-- main.py                         # Request, startup, graph invocation, and output
|-- docs/
|   |-- plan.md                     # Architecture, project structure, and acceptance review
|   |-- todo.md                     # Detailed staged implementation checklist
|   `-- verification-results.json   # Sanitized live observations and usage
|-- scripts/
|   `-- verify_live.py              # Explicit live checks; never run by pytest
|-- src/
|   `-- plan_and_execute/
|       |-- __init__.py              # Package identity and version
|       |-- config.py               # Validated environment settings
|       |-- models.py               # Plans, actions, evidence, and responses
|       |-- reporting.py            # Progress output and cited final-answer rendering
|       |-- llm/
|       |   |-- __init__.py
|       |   `-- gateway.py          # Local provider routing and client factory
|       |-- agent/
|       |   |-- __init__.py
|       |   |-- state.py            # Typed graph state and reducers
|       |   |-- graph.py            # Nodes, edges, routing, and budget guards
|       |   |-- prompts.py          # Planner, executor, review, and answer prompts
|       |   `-- nodes/
|       |       |-- __init__.py
|       |       |-- common.py        # Shared model/snapshot context and state helpers
|       |       |-- planner.py       # Initial plan or clarification
|       |       |-- executor.py      # One grounded tool action per invocation
|       |       |-- reviewer.py      # Completion assessment and next-action decision
|       |       |-- replanner.py     # Pending-work revisions preserving completed steps
|       |       `-- responder.py     # Validated cited response or deterministic fallback
|       |-- tools/
|       |   |-- __init__.py
|       |   |-- registry.py         # Allowed tools and validated dispatch
|       |   |-- orders.py            # Read-only mock order lookup
|       |   |-- tracking.py          # Read-only mock shipment lookup
|       |   `-- policies.py          # Deterministic policy-topic and keyword search
|       `-- data/
|           |-- __init__.py
|           |-- fixtures.py         # Validated package resources and scenario clock
|           |-- orders.json         # Synthetic orders and promised delivery dates
|           |-- tracking.json       # Synthetic carrier scans and unavailable markers
|           |-- policies.json       # Mock policy excerpts and stable source IDs
|           `-- scenarios.json      # Requests, expected policies, and outcomes
`-- tests/
    |-- .gitkeep                    # Original test-directory placeholder
    |-- conftest.py                 # Offline isolation, fake models, scripts, and clocks
    |-- test_config.py              # Settings and provider selection
    |-- test_gateway.py             # Request routing, JSON repair, retries, and deadlines
    |-- test_models.py              # Contract, dependency, evidence, and citation validation
    |-- test_fixtures.py            # Fixture consistency and package resource loading
    |-- test_tools.py               # Read-only tools, dispatch, and source preservation
    |-- test_nodes.py               # Individual nodes and replanning sequences
    |-- test_node_boundaries.py     # Evidence sufficiency and bounded context
    |-- test_workflow.py            # Compiled graph and scenario routing
    |-- test_limits_and_failures.py # Execution budgets and termination paths
    `-- test_main.py                # Script startup, rendering, and fake-client flow
```

The startup path is `main.py` -> settings and local gateway -> `agent/graph.py` -> agent nodes -> validated tool dispatch. `reporting.py` observes state updates and renders the final cited answer. The graph owns execution limits; the gateway owns provider routing and bounded model-request retries.

The uv project installs the `src` package, so `main.py` imports it without changing `sys.path`. JSON fixtures are packaged and loaded through package resources, independent of the working directory. Local environments, caches, tool state, built wheels, and temporary output directories are omitted from this source tree.

## Implementation phases

1. **Foundation:** Initialize the uv project, dependencies, root-level `main.py`, settings, and environment template. Implement the local provider router and centralized client factory.
2. **Tools and contracts:** Define the structured models, create fixture scenarios, and implement validated read-only tools and deterministic policy lookup.
3. **Workflow:** Implement graph state, planning, one-action execution, review, replanning, and evidence-backed responses. Add budgets, deadlines, and controlled failure paths.
4. **Verification:** Test the scenarios with a fake model client. Add an explicitly invoked gateway smoke check for each configured route and document the results.
5. **Documentation:** Explain configuration, running `main.py`, editing the example request, example investigations, provider limitations, and how to add a tool or scenario.

Development commands from the project root:

```powershell
uv sync
uv run python main.py
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

## Validation and acceptance criteria

- `uv run python main.py` starts the investigation using the request defined in the script, without command-line arguments.
- A configured run selects DeepSeek by default; setting `LLM_DEFAULT_ROUTE` to `openai` selects that provider's API, key, and configured model ID.
- A normal investigation produces an explicit plan, validated tool calls, and a final answer with valid evidence references.
- A delivered-but-missing scenario triggers a meaningful revision when the initial plan requires one, and follows the relevant fixture policy.
- Missing input, missing records, and unavailable tracking produce clarification or an incomplete result without invented facts.
- Invalid tool names or arguments never reach a tool implementation.
- Model output errors, gateway failures, and repeated ineffective actions produce bounded recovery or controlled termination.
- Tool-call, revision, and runtime limits are enforced across retries and replanning.
- Offline tests use a fake model and make no paid gateway calls. Live route smoke checks run only when explicitly requested.
- The script prints plan progress, tools used, revisions, and the final outcome without exposing credentials or private model reasoning.
- Ruff checks and the offline test suite pass.

### Version-one acceptance review

Reviewed December 8, 2026 against the implementation, 205 passing offline tests, and the recorded Stage 9 observations. The review covers the version-one mock, single-order task. It does not certify arbitrary generated text or untested provider workflows.

| Acceptance criterion                                                                                                 | Evidence                                                                                                                                 | Review result                                                                            |
| -------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------- |
| Start with `uv run python main.py`, using the editable request and no arguments                                      | [Startup tests](../tests/test_main.py): guarded full script with fake model/chat client, import safety, and uv configuration preflight   | Verified                                                                                 |
| Default DeepSeek and selectable OpenAI provider, model, and key                                                 | [Configuration tests](../tests/test_config.py), [gateway tests](../tests/test_gateway.py), and recorded route smoke checks               | Offline routing verified; DeepSeek observed live; OpenAI live pending |
| Explicit plan, validated tool calls, and cited normal answer                                                         | [Compiled workflow tests](../tests/test_workflow.py) and live overdue-order result                                                       | Verified for tested scenarios                                                            |
| Replan when delivery evidence invalidates an initial delay plan                                                      | [Node tests](../tests/test_nodes.py) and `delivered-but-missing-replan` live observation                                                 | Verified: one live revision, completed order/tracking steps preserved                    |
| Clarify missing input and handle unknown orders or unavailable tracking                                              | Workflow, tool, and startup scenario tests                                                                                               | Verified for the documented fixtures; no invented lookup IDs or missing-record sources   |
| Reject invalid tool names/arguments before a handler runs                                                            | [Tool tests](../tests/test_tools.py), including dispatch spies and input revalidation                                                    | Verified                                                                                 |
| Bound malformed-output repair, service-error retries, and no-progress recovery                                       | Gateway, node, and compiled workflow tests; live HTTP 429 retry and schema repairs                                                       | Verified; one schema-repair attempt, shared transient retry budget                       |
| Enforce tool, revision, runtime, and recursion boundaries                                                            | [Limits/failure tests](../tests/test_limits_and_failures.py), including deadline-bounded requests and preservation of late tool evidence | Verified; interruption of blocking synchronous clients remains cooperative               |
| Keep offline tests free of paid requests and live checks explicit                                                    | Socket-blocking/environment-isolating `conftest.py`, blank-key subprocess preflight, separate live-check script                          | Verified for the offline suite                                                           |
| Print progress, tools, revisions, and final citations without exposing configured keys or private reasoning metadata | Startup output tests and report credential scan; reporting only renders public structured fields                                         | Verified for default output and recorded checks                                          |
| Pass lint, formatting, and offline checks                                                                            | Stage 10 rerun: 205 tests; Ruff lint and format checks pass                                                                              | Verified                                                                                 |

The local collection gate assumes one order/tracking/policy recommendation task. It can skip remaining pending work after the applicable policy is reviewed; adding another required information source must change that gate and the responder's evidence rules. A `complete` result means enough evidence for a recommendation, not that a parcel was recovered or a refund/case processed.

Citation validation confirms that IDs refer to recorded evidence. Semantic correctness and policy applicability still involve model judgment, and the English-oriented action-claim guard is not a general factual verifier. All records and policies are synthetic with a fixed domain clock. Clarification requires editing the request and starting another run; persistence, multi-turn handling, and live business-system integrations remain optional work.

The [README](../README.md#recorded-examples) contains the normal and controlled-replanning examples, tool/result contracts, [extension instructions](../README.md#extending-the-project), and [remaining limits](../README.md#remaining-limits). The original live observations and earlier failed attempts stay in [verification-results.json](verification-results.json). No new live requests were needed for this documentation review. OpenAI live access remains unverified.

## Later extensions

Evaluate the [models-by-role experiment](#proposed-experiment-models-by-role), beginning with a faster executor while keeping the other roles on the existing DeepSeek baseline.

After the explicit workflow works reliably, compare it with a LangChain `create_agent` baseline using the same tools, fixtures, and model route. Measure scenario success, evidence quality, tool calls, model calls, latency, and usage. Adopt further complexity only when that comparison identifies a benefit.

Potential later work includes persistent checkpoints, multi-turn clarification, a web UI, live authenticated order APIs, and approval pauses before external actions.
