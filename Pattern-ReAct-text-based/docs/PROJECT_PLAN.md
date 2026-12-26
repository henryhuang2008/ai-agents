# Project plan: customer support with text-based ReAct and policy retrieval

## Basic ReAct

ReAct means **Reasoning and Acting**. The agent alternates between deciding what to do and taking an action, then uses the action's result to decide what to do next:

```text
User: Where is my order?

Thought: I need the order details.
Action: get_order
Action Input: {"order_id": "ORD1001"}

Observation: The order shipped and is expected tomorrow.

Thought: I have enough information to answer.
Final Answer: Your order has shipped and is expected tomorrow.
```

The cycle is **decide → act → observe → decide again** until the agent can answer. In this project, the model writes `Action` and `Action Input` as text; the application parses that text, runs the selected tool, and sends its result back as an `Observation`. The agent loop is implemented explicitly in Python, while LangChain supplies model and message integrations. LangGraph is not used.

Status: Stages 1–10 implemented; observed evaluation results and limits recorded in todo.md
Date: 2026-12-07
Updated: 2026-12-08 — DeepSeek is now the default chat provider; live DeepSeek checks were not requested.
Updated: 2026-12-12 — Removed the vector database and hosted embeddings; policy RAG now uses local keyword search over Markdown sources.
Implementation note: the retrieval simplification is recorded in the current architecture; it has not been run through the test suite.

Implementation checklist: [todo.md](todo.md).

## 1. Objective

Build a Python customer support agent that helps customers track orders and request product replacements. The agent uses a text-based ReAct loop to select tools, inspect their results, and answer the customer. Return-policy guidance comes from retrieval-augmented generation (RAG) over local policy documents, retrieved with a lightweight keyword search.

Use `uv` to manage Python, dependencies, and the virtual environment. Run the application through ordinary Python scripts using VS Code or another IDE's Run/Debug action. Start with simulated business services so the complete workflow is reproducible without access to a store's production systems.

### Agreed design decisions

- Use text-based ReAct only. Do not use native function calling, `bind_tools`, or a high-level agent factory that silently chooses native tool calling.
- Use LangChain components for chat models and message handling. Implement the agent loop and small local policy search explicitly so their behavior is easy to understand.
- Use DeepSeek as the default chat LLM through the project LLM gateway. OpenAI remains an explicitly selected optional alternative.
- Do not use a vector database or hosted embedding service. Rank a small policy corpus locally using keyword overlap; policy lookup requires no embedding key or ingestion step.
- Use RAG for policy interpretation. Do not implement a separate hardcoded return-eligibility rules engine.
- Retrieve policy passages directly in `get_return_policy`; let the main agent generate the customer-facing explanation from that evidence. A second policy-answering LLM is unnecessary for the initial version.
- Require explicit customer confirmation before creating a simulated replacement.
- Provide Python script entry points with editable settings and `main()` functions. Do not build an application CLI, command parser, console entry point, or interactive terminal menu.
- Keep the agent callable from Python so scripts, tests, and future interfaces share the same application API. A web interface, production integrations, and LangGraph orchestration are optional later work.

## 2. Real-world scenario and scope

Example customer request:

> My headphones arrived yesterday, but one side does not work. Can I get a replacement, and when would it arrive?

The agent should retrieve the authenticated customer's order, locate the relevant defect/replacement policy, check inventory, and estimate delivery. It should explain the available option with a policy citation and ask for confirmation. Only a subsequent explicit confirmation can submit the replacement.

Initial capabilities:

- Look up order status and delivery details.
- Find and cite applicable policy passages.
- Explain replacement eligibility using the policy and order facts.
- Check replacement inventory and estimated delivery.
- Ask for missing information or clarification.
- Create a simulated replacement after confirmation.
- Handle unsupported requests, missing evidence, and tool failures without inventing outcomes.

Initial exclusions: real payments, real refunds, carrier bookings, live customer accounts, a public deployment, and a comparison with native tool calling. Fixture data must be synthetic.

## 3. Technology choices

| Area | Initial choice | Purpose |
| --- | --- | --- |
| Language | Python 3.12 | Stable baseline for the project |
| Project tooling | `uv` and `pyproject.toml` | Python installation, environment, dependencies, scripts |
| LLM gateway | Project gateway over `langchain-core` | Shared text-generation contract, provider selection, errors, usage |
| Default chat provider | DeepSeek through `httpx` and shared LangChain message normalization | Non-thinking text generation for the ReAct loop |
| Optional chat provider | OpenAI through `langchain-openai` | Explicitly selected alternative, installed with the `openai` dependency extra |
| Policy retrieval | Python keyword overlap over local Markdown chunks | Small, inspectable corpus search with no vector database or embedding service |
| Text splitting | `langchain-text-splitters` | Preserve headings and nearby policy qualifications in bounded excerpts |
| Validation/configuration | `pydantic`, `pydantic-settings` | Tool argument validation and environment settings |
| Execution | Plain Python scripts and IDE Run/Debug | Editable example inputs, normal breakpoints, readable results |
| Transaction state | Python standard-library SQLite | Durable confirmations, replacements, and idempotency |
| Verification | `pytest`, Ruff | Behavior checks, linting, formatting |

Keep chat model IDs configurable because provider availability changes. The DeepSeek default is `deepseek-flash` at `https://api.deepseek.com`, as documented in the [official DeepSeek API reference](https://api-docs.deepseek.com/). Its request explicitly disables thinking and uses ordinary non-streaming chat text. This adapter is verified with mocked HTTP; live behavior has not been tested. Policy text and questions stay local to the application.

Use a `src/` package layout and commit `uv.lock`. DeepSeek uses the existing `httpx` dependency. Put `langchain-openai` in `[project.optional-dependencies].openai`; install that extra only when OpenAI chat is wanted. Import the optional adapter lazily so the default DeepSeek workflow works without the OpenAI integration package.

### LLM gateway contract and routing

The LLM gateway is an in-process Python abstraction with DeepSeek and optional OpenAI adapters. It does not require a separately hosted gateway service. If a specific external gateway is required later, add its endpoint/adapter behind the same interface. DeepSeek is verified with mocked HTTP; live behavior has not been tested.

- Expose a provider-neutral `generate(messages) -> ChatResult` method. The result contains text, provider, model, and optional token usage, request ID, and timing metadata.
- Select the adapter from `LLM_PROVIDER`, defaulting to `deepseek`; use the corresponding provider-specific model setting. Validate only the credentials required for the selected service.
- Use ordinary DeepSeek chat HTTP requests or optional `ChatOpenAI`. DeepSeek requests include `thinking={"type":"disabled"}` and `stream=false`. Do not attach native tool schemas or introduce provider-managed agent execution.
- Keep ReAct prompts and parsing in the agent package. Adapters translate messages and normalize responses; they do not interpret actions or execute tools.
- Normalize authentication, rate-limit, timeout, and unavailable-model errors. Apply bounded retries for transient failures at one layer to avoid multiplying SDK and gateway retries.
- Do not silently switch models or providers on failure. OpenAI requires explicit selection, its own credentials, and the optional dependency extra.
- Provide a fake gateway for local tests. Application code, tools, and scripts must not directly construct chat provider clients outside the adapters.

There is no embedding factory or index lifecycle in the current design.

## 4. Architecture

```text
Python script / IDE Run or Debug
      |
      v
Conversation session + trusted customer context
      |
      v
Text-based ReAct runner <----> LLM gateway <----> DeepSeek (default)
      |                              |
      |                              +--------> OpenAI (optional selection)
      |
      | parse Action + Action Input
      v
Tool registry + argument validation
      |
      +-- get_order --------------------> synthetic order repository
      +-- get_return_policy ------------> trusted metadata filtering + local keyword search
      |                                            |
      |                                            v
      |                                    cited policy passages
      +-- check_inventory --------------> synthetic inventory repository
      +-- estimate_delivery ------------> synthetic delivery estimates
      +-- create_replacement -----------> confirmation checks + SQLite state
      |
      v
Structured tool result rendered as Observation
      |
      +-------------------------------> next model iteration or final answer
```

The runner owns execution, history, limits, and error handling. The model proposes actions but cannot invoke arbitrary Python or bypass the tool registry. Business tools operate through repository interfaces so fixture implementations can later be replaced with real services. A reusable application factory initializes configuration, the LLM gateway, local policy retrieval, repositories, and the runner; the scripts call this API directly.

## 5. Text-based ReAct protocol

Each model response must contain exactly one action or one final answer. For an action, use two labels with a single-line JSON object for the arguments:

```text
Action: get_order
Action Input: {"order_id": "ORD-1001"}
```

The application executes the tool and appends its serialized result:

```text
Observation: {"ok": true, "data": {"order_id": "ORD-1001", "status": "delivered", "delivered_at": "2026-12-06"}}
```

When sufficient evidence is available, the model responds:

```text
Final Answer: <customer-facing answer with policy citations where applicable>
```

This retains the action/observation feedback loop without requiring the model to disclose private reasoning or emit `Thought:` traces. Debugging views show actions, observations, citations, timings, and errors.

Runner behavior:

1. Build messages from the system instructions, trusted session context, bounded conversation history, and the customer's request.
2. Call the LLM gateway for normal text generation using the selected provider; do not attach native tool schemas.
3. Parse the entire response against the allowed text protocol. Reject mixed action/final outputs, multiple actions, unknown labels, and extra executable instructions.
4. Resolve the action against the registered tools and validate its JSON arguments with Pydantic.
5. Execute the tool and append the action and resulting observation to history.
6. Continue until a final answer, a request for customer input, or a configured limit is reached.

Allow one format-repair attempt per malformed response, with a total repair budget per turn. Start with a configurable maximum of eight executed actions per customer turn, plus model/tool timeouts. Limits must terminate the loop with a clear message, not a fabricated answer. Cap observation and history sizes while retaining required evidence and pending confirmation state.

## 6. Tools and data contracts

Every tool returns a common envelope: `ok`, `data`, and `error`. Errors include a stable code, a safe message, and whether retrying might help. Source citations belong inside the policy tool's `data` payload.

| Tool | Model-supplied arguments | Main result |
| --- | --- | --- |
| `get_order` | `order_id` | Authorized order items, product/category IDs, purchase/delivery dates, region, status |
| `get_return_policy` | `order_id`, `item_id`, `question` | Applicable policy excerpts, citation metadata, retrieval status |
| `check_inventory` | `product_id` | Availability and stock information for a replacement |
| `estimate_delivery` | `product_id`, `region` | Estimated delivery range and assumptions |
| `create_replacement` | `order_id`, `item_id`, `confirmation_id` | Simulated replacement ID, status, and estimated delivery |

`get_return_policy` resolves category, region, and transaction dates from the authorized order. Do not trust model-supplied metadata to select a more favorable policy. Each policy excerpt carries a stable citation ID, document title, section, source path, policy version, and effective dates.

The Python script supplies a trusted fixture customer identity through application configuration. Tools enforce ownership using session context rather than an identity invented by the model. Dates use an injected clock and an explicit business timezone so demonstrations and tests are repeatable.

## 7. RAG design for return policies

### Source documents and runtime retrieval

Keep the approved policy corpus in Markdown files separate from prompts and fixture orders. Each file carries JSON front matter for `policy_id`, `version`, `title`, `regions`, `product_categories`, effective dates, date basis, overrides, conflicts, and links to related sections. Clauses are grouped beneath level-two headings.

There is no ingestion script, embedding API, vector database, or persistent index. On a policy lookup, the application loads and validates the small source corpus, splits sections into bounded chunks, and builds stable citation IDs from document/version/section/content. Changes to Markdown files take effect on the next lookup.

Runtime lookup:

1. Resolve region, category, purchase/delivery dates, and request date from the authorized order and business clock. Model-supplied metadata cannot widen or change this scope.
2. Select policy versions whose declared scope and effective dates apply. This metadata filtering narrows documents; it does not decide return eligibility.
3. Tokenize the customer's question plus product/category text and rank eligible chunks by normalized keyword overlap. Return a bounded number of matching passages, including required linked exception sections.
4. Preserve source text verbatim with citation metadata and return `found`, `no_applicable_policy`, `insufficient_evidence`, or `conflicting_evidence`.

This local lexical search is intentionally simple. It is deterministic and private, but it can miss synonyms and paraphrases; a keyword score is not a confidence value and does not establish that a passage supports the answer. Use the labeled retrieval cases and human review to inspect coverage. If the corpus grows or semantic matching becomes necessary, a vector service can be considered as a later extension.

### Answer generation

The main ReAct agent combines order facts and retrieved passages to explain the policy. The prompt requires citations for policy claims, distinguishes estimates from guarantees, and instructs the agent to ask for clarification when evidence is incomplete.

Preserve source passages rather than replacing them with an unsupported summary. Validate that cited IDs exist in the evidence supplied for the turn; review separately whether cited text actually supports the claim. If evidence is missing or contradictory, explain the uncertainty and do not submit a replacement.

This is a RAG-only policy decision design: there is no second, hardcoded eligibility engine. Code still validates inputs, customer ownership, confirmation, and transaction integrity. LLM interpretation can be wrong, so initial writes remain simulated; production authorization requires a separate design review.

## 8. Confirmation and conversation state

After finding a supported replacement option, record a pending proposal containing the customer/order/item, proposed operation, relevant policy citations, estimate, creation time, and expiry. Ask the customer to confirm that specific proposal.

On the next customer turn, bind an unambiguous confirmation to the still-current proposal. A trusted application component creates the confirmation record; the model cannot create one by claiming the customer already agreed. If the reply changes the request or is ambiguous, clarify instead.

Stage 8 implements an exact `confirm PROP-…` or `cancel PROP-…` customer-message protocol. Bare acknowledgments ask for clarification; another new request supersedes the old proposal. These are Python session messages, not CLI commands. Confirmed writes are routed in application code before model generation; the model's text-action allowlist remains read-only. A proposal expires after `PROPOSAL_TTL_SECONDS` (900 by default), and its confirmation shares that deadline.

`create_replacement` verifies the confirmation record belongs to this customer and proposal, is unexpired, and has not been consumed. Recheck inventory before committing. If the proposal materially changes, obtain new confirmation. Use an idempotency key and a SQLite transaction so a retry cannot create duplicate replacements. A consumed confirmation returns the existing replacement result for the same operation.

Persist pending proposals and replacement records in SQLite. Keep model conversation history in memory initially; a new script execution may resume a stored proposal only after loading its trusted context. Never infer persisted state from an old natural-language answer.

The SQLite ledger is explicitly initialized once from synthetic fixture stock and then supplies inventory reads as well as transactional decrements. `BEGIN IMMEDIATE`, conditional stock updates, and unique confirmation/proposal/operation keys protect concurrent submissions and retries. One full-quantity replacement per customer/order/item is supported. Revalidation checks current source-backed citations, scope, completeness, ownership, quantity, expiry, and estimate against current policy files. Code does not decide semantic return eligibility. A committed retry returns the existing `SIM-REPL-…` record even after expiry; a new uncommitted operation needs current evidence and confirmation.

## 9. Proposed project structure

This tree reflects the current implementation, including the shared `models/` package and the 2026-12-12 switch to local keyword retrieval. Package initialization files are shown; Python bytecode, test caches, build output, and the uv virtual environment are omitted for readability. `.env` and generated `.local/` content remain private and ignored.

```text
ReAct/
├── docs/
│   ├── PROJECT_PLAN.md              # Architecture, structure and implementation plan
│   └── todo.md                      # Stage checklist, verification results and limits
├── pyproject.toml                   # Package/build metadata, dependencies and tool config
├── uv.lock                          # Locked dependency versions
├── .python-version                  # Python 3.12
├── .env.example                     # Shareable settings template without credentials
├── .env                             # Private local credentials/settings; ignored
├── .gitignore
├── README.md                        # Setup, IDE execution, examples and evaluation guide
├── run.py                           # Customer support demo; stops at the proposal by default
├── evaluate.py                      # Offline default or explicitly selected live evaluation
├── .vscode/                         # Optional shared IDE configuration
│   ├── extensions.json              # Recommended Python/debugger extensions
│   ├── launch.json                  # Debug launches for the Python entry scripts
│   └── settings.json                # uv interpreter and pytest discovery defaults
├── src/
│   └── react_support/
│       ├── __init__.py
│       ├── app.py                   # Application factory and customer session API
│       ├── config.py                # Typed settings, service checks and project paths
│       ├── models/
│       │   ├── __init__.py
│       │   ├── business_models.py   # Order, OrderItem, Inventory and DeliveryEstimate
│       │   └── schemas.py           # ContractModel, NonEmptyStr and UTC Timestamp
│       ├── llm/
│       │   ├── __init__.py
│       │   ├── gateway.py           # Text generation, provider routing and bounded retries
│       │   ├── errors.py            # Safe normalized provider errors
│       │   ├── schemas.py           # ChatMessage, ChatResult, usage and error contracts
│       │   └── providers/
│       │       ├── __init__.py
│       │       ├── _common.py       # Plain LangChain chat invocation/normalization
│       │       ├── deepseek.py      # Default DeepSeek HTTP text adapter
│       │       └── openai.py        # Optional, lazily imported OpenAI chat adapter
│       ├── agent/
│       │   ├── __init__.py
│       │   ├── runner.py            # Text ReAct loop, history, limits and confirmation route
│       │   ├── parser.py            # Strict Action/Action Input/Final Answer parser
│       │   ├── prompts.py           # Trusted text instructions and response templates
│       │   ├── grounding.py         # Current-turn facts, citations and offer prerequisites
│       │   └── state.py             # Sessions, traces, proposals, confirmations and results
│       ├── tools/
│       │   ├── __init__.py
│       │   ├── _common.py           # Safe typed observation envelopes
│       │   ├── registry.py          # Customer-bound allowlist and argument validation
│       │   ├── schemas.py           # Tool arguments, descriptions and result contracts
│       │   ├── orders.py            # get_order
│       │   ├── policies.py          # get_return_policy
│       │   ├── inventory.py         # check_inventory and estimate_delivery
│       │   └── replacements.py      # Trusted create_replacement write tool
│       ├── rag/
│       │   ├── __init__.py
│       │   ├── documents.py         # Policy metadata, relationships and stable chunks
│       │   ├── evidence.py          # Complete evidence bundles and structural conflicts
│       │   ├── retrieval.py         # Scoped local keyword search and evidence revalidation
│       │   └── schemas.py           # Policy, citation and evidence contracts
│       ├── services/
│       │   ├── __init__.py
│       │   ├── errors.py            # Safe business-service failures
│       │   ├── orders.py            # Trusted customer identity and item selection
│       │   ├── clock.py             # Injectable system/fixed/business clocks
│       │   ├── repositories.py      # Repository interfaces, fixtures and initial stock
│       │   ├── confirmations.py     # Proposal lifecycle and explicit customer confirmations
│       │   └── transactions.py      # SQLite state, stock updates and idempotency
│       └── evaluation/
│           ├── __init__.py
│           ├── runner.py            # Isolated trials, metrics, artifacts and review application
│           ├── scoring.py           # Mechanical checks and bound semantic reviews
│           ├── schemas.py           # Scenario, expectation, report and review contracts
│           └── offline.py           # Scripted text model
├── data/
│   ├── policies/                    # Synthetic versioned Markdown policy corpus
│   │   ├── general_returns_v1.md
│   │   ├── general_returns_v2.md
│   │   ├── defective_audio_v2.md
│   │   ├── singapore_audio_v2.md
│   │   ├── accessories_v2.md
│   │   └── replacement_process_v1.md
│   └── fixtures/
│       ├── orders.json
│       ├── inventory.json
│       └── delivery_estimates.json
├── evals/
│   ├── retrieval_cases.json          # Eight labeled local-keyword retrieval cases
│   └── support_scenarios.json        # 22 support scenarios with explicit turns/expectations
├── tests/
│   ├── __init__.py
│   ├── conftest.py                   # Synthetic fixtures, environment and network isolation
│   ├── unit/                        # Models, settings, clocks, gateway, parser and tools
│   ├── integration/                 # Local policy retrieval/SQLite, application and evaluation flows
│   └── support/
│       ├── __init__.py
│       └── fakes.py                 # Offline gateway and client test doubles
└── .local/                          # Generated as needed; ignored and retained explicitly
    ├── state.sqlite3                # Demo proposals, confirmations, stock and replacements
    ├── evaluations/                 # Unique runs, reports, reviews and private state
    └── uv-cache/                    # Workspace-local dependency cache
```

`models/business_models.py` defines shared business data; `models/schemas.py` defines the validation building blocks those models use. Feature-specific `schemas.py` files stay with their respective packages. There are no root-level `domain.py` or `schemas.py` modules in `react_support`.

The application entry points are ordinary Python scripts for IDE Run/Debug, with no application CLI. They perform no work on import. Evaluation databases remain separate from demo state; optional trace data is returned in responses rather than automatically written to a traces folder.

## 10. Python script execution and IDE workflow

### Environment setup with uv

Use `uv` for environment management only; the application itself has no command-line interface. Planned one-time setup from the repository root after scaffolding:

```powershell
uv python install 3.12
uv python pin 3.12
uv sync --locked
Copy-Item .env.example .env
```

During initial scaffolding, run `uv lock` to create the lockfile before using `uv sync --locked`. Use `uv add` for runtime dependencies and `uv add --dev` for development dependencies. The default `uv sync --locked` installs the DeepSeek workflow and local keyword retrieval. To enable optional OpenAI chat support, synchronize with `uv sync --locked --extra openai`; this manages dependencies and does not create an application CLI. Configure package build metadata so synchronization installs `react_support` editably from `src/`; scripts must not modify `sys.path` or require a custom `PYTHONPATH`. A workspace-local cache can be selected with `--cache-dir .local/uv-cache`.

### Run from VS Code or another IDE

1. Open the project folder and select the `uv`-created interpreter: `.venv/Scripts/python.exe` on Windows or `.venv/bin/python` on macOS/Linux.
2. Copy `.env.example` to `.env` only if it does not already exist. Preserve existing keys. Set `DEEPSEEK_API_KEY`; optionally configure OpenAI if selecting that chat provider. No embedding key or endpoint is needed.
3. Open `run.py`, edit the customer ID and example messages near the top, and use Run/Debug to execute the support scenario. Read the answers and optional traces in the IDE's output console.
4. To investigate behavior, place breakpoints in the parser, retrieval code, or tool implementations and start the script with the IDE debugger.
5. Run `evaluate.py` separately for offline evaluation, or explicitly select live mode/case IDs/repetitions when hosted evaluation is wanted. Configure local tests through the IDE's pytest integration, such as VS Code's Testing panel.

VS Code debug configurations launch the selected Python file using the workspace's selected interpreter and load the workspace `.env`; they must not wrap a shell command. Other IDEs can use equivalent Python run configurations. No application subcommands, required process arguments, or terminal input loop are needed.

### Script responsibilities and callable API

| Script | Editable inputs | Behavior |
| --- | --- | --- |
| `run.py` | Fixture customer ID, list of customer messages, trace toggle | Create one session, process messages sequentially, print answers and citations |
| `evaluate.py` | Mode, case IDs, repetitions, output/review paths | Default offline suite or explicitly selected live scenarios with isolated results |

Every script has `main()` and an `if __name__ == "__main__":` guard. Importing a script must not call a provider, ingest documents, or create replacements. Put reusable behavior in `src/react_support`; keep script entry points thin.

The application API exposes `create_app()`, `application.create_session(customer_id=..., session_id=None)`, and `session.handle_message(message)`. The typed response includes the customer-facing answer, citations, optional traces, status, safe error, pending proposal, and simulated replacement when present. The factory validates local policy documents and selected chat settings before initializing state. These are Python methods and data objects, not process commands.

`run.py` starts with a single example message and stops after presenting the answer or replacement proposal. To demonstrate a confirmed replacement, send an explicit follow-up through the same session API while debugging, or set `RESUME_SESSION_ID` to the printed session ID and replace `CUSTOMER_MESSAGES` with the exact customer's confirmation. Do not rerun the original request before confirming: it supersedes the prior proposal. `SHOW_TRACE` prints a summary that omits tool payloads and model reasoning. Do not generate confirmation automatically when a proposal appears. Previously persisted replacements remain protected against duplicates across runs.

Resolve the project `.env`, fixture files, policy sources, and generated data paths against an explicit project root derived from the installed project's location, rather than the process's current working directory. Relative paths supplied in settings resolve against that root. Run scripts successfully even if an IDE uses a different working directory. Policy sources are loaded directly; no index rebuild or hosted embedding request is needed.

Planned environment variables:

| Variable | Purpose |
| --- | --- |
| `LLM_PROVIDER` | Chat provider selected by the gateway; default `deepseek`, optional alternative `openai` |
| `DEEPSEEK_API_KEY` | Required for DeepSeek chat; blank in the shareable template |
| `DEEPSEEK_MODEL` | Default `deepseek-flash`; configurable model ID |
| `DEEPSEEK_BASE_URL` | Default `https://api.deepseek.com`; validated API base URL |
| `OPENAI_API_KEY` | Required only when OpenAI chat is explicitly selected |
| `OPENAI_MODEL` | Configurable OpenAI chat model, used only with `LLM_PROVIDER=openai` |
| `OPENAI_BASE_URL` | Optional endpoint override for the OpenAI adapter |
| `LLM_TIMEOUT_SECONDS` | Gateway request timeout |
| `LLM_MAX_RETRIES` | Bounded transient retry budget; avoid nested SDK retries |
| `POLICY_SOURCE_DIR` | Approved source documents; default `data/policies` |
| `POLICY_CHUNK_SIZE`, `POLICY_CHUNK_OVERLAP` | Default `600`/`100` estimated tokens; overlap must be smaller than size |
| `POLICY_CANDIDATE_COUNT` | Default `8` highest keyword-overlap chunks to consider |
| `POLICY_MAX_EXCERPTS`, `POLICY_MAX_EVIDENCE_CHARS` | Default `4` excerpts/`16000` text characters; incomplete mandatory bundles are flagged |
| `STATE_DB_PATH` | SQLite state; default `.local/state.sqlite3` |
| `PROPOSAL_TTL_SECONDS` | Proposal/confirmation lifetime; default `900`; restarting does not extend it |
| `BUSINESS_TIMEZONE` | Explicit business timezone, documented in the fixtures |
| `MAX_AGENT_STEPS` | Action limit per turn; initial default eight |
| `AGENT_MAX_REPAIRS`, `AGENT_MAX_IDENTICAL_ACTIONS` | Default `3` repairs per turn and `2` identical executed actions |
| `AGENT_MAX_MESSAGE_CHARS`, `AGENT_MAX_MODEL_OUTPUT_CHARS` | Default `4000` customer/`16000` model characters |
| `AGENT_MAX_OBSERVATION_CHARS`, `AGENT_MAX_HISTORY_CHARS` | Default `24000` observation/`64000` input-history characters |
| `AGENT_MODEL_TIMEOUT_SECONDS`, `AGENT_TOOL_TIMEOUT_SECONDS`, `AGENT_TURN_TIMEOUT_SECONDS` | Default `180`/`180`/`300`; checked at synchronous call boundaries; SDK timeouts handle network I/O |
| `TRACE_ENABLED` | Optional redacted diagnostic tracing |

For the default provider, set `DEEPSEEK_API_KEY` locally and keep `LLM_PROVIDER=deepseek`. To select OpenAI, install the OpenAI extra, set `LLM_PROVIDER=openai`, and supply its key/model. Require only the selected chat provider's credentials. Policy retrieval uses local files and does not depend on the selected chat provider. Changing settings takes effect on the next script execution; application code does not change.

Local tests use a fake gateway and local policy files; they require no API credentials or model downloads. Default evaluation is offline, with an explicitly scripted provider label. Hosted evaluation uses the selected provider, now DeepSeek by default, and is explicitly selected/labeled. No live DeepSeek verification was requested during the provider migration.

## 11. Implementation milestones

### Milestone 1: project foundation and synthetic data

Create the `uv` package, Python script entry points, application factory, IDE configurations, example environment, README, and ignored local paths. Implement the LLM gateway with the default DeepSeek adapter and optional OpenAI adapter. Define realistic orders, inventory, estimates, and versioned policy documents. Implement fixture-backed repositories and typed tool contracts.

Done when a developer can install from the lockfile, select the environment in their IDE, and inspect synthetic order data through the Python repository API without a model call. Fake-gateway tests must verify provider routing, lazy optional imports, normalized errors, bounded retries, and credential validation for only the selected services.

### Milestone 2: RAG policy retrieval

Validate local policy metadata, split stable cited chunks, and rank scoped passages with local keyword overlap. Add labeled retrieval cases and preserve version, region/category, date, evidence-budget, and citation checks.

Done when the application loads policies directly from Markdown without a setup/indexing step, returns applicable passages for the initial policy scenarios, and missing/conflicting evidence produces explicit statuses. Keyword retrieval runs offline and requires no embedding provider.

### Milestone 3: text-based ReAct runner

Implement the prompt, strict parser, tool registry, observations, bounded repair, timeouts, and final-answer handling. Connect the read-only tools and make tool traces optional.

Done when running `run.py` through IDE Run/Debug produces a cited replacement proposal through the selected chat gateway using ordinary text model outputs and no native tool calls. With the optional extra installed, OpenAI uses the same runner and scripts after configuration changes only.

### Milestone 4: confirmation and simulated replacements

Implement trusted pending proposals, confirmation handling, SQLite persistence, stock rechecks, and idempotent replacement creation.

Done when explicit confirmation creates exactly one replacement, while missing/expired confirmation and repeated or changed requests are handled correctly.

### Milestone 5: evaluation and documentation

Run the scenario suite, inspect unsupported claims and citation errors, tune retrieval/prompts, and document the complete demonstration. Record the selected provider/models and the run configuration with evaluation results.

Done when the acceptance criteria below are met and the README provides a reproducible setup and demonstration.

## 12. Verification and acceptance criteria

Use behavior-focused tests for the risks introduced by parsing model output, retrieving policy evidence, and creating stateful replacements.

Required scenarios:

- Defective delivered product with a supported replacement and available stock.
- Request outside the documented return window.
- Regional or category exception overriding a general clause.
- Order governed by an older applicable policy version.
- Missing order, unauthorized order, or ambiguous item selection.
- Replacement unavailable or inventory changing after the proposal.
- Missing, irrelevant, contradictory, or prompt-injection-like policy content.
- Malformed action JSON, unknown tools, repeated actions, and iteration exhaustion.
- Transient model/retrieval/tool failure, with no invented success.
- Gateway provider selection, missing selected-provider credentials, invalid provider/model settings, and no silent cross-provider fallback.
- Explicit, ambiguous, expired, and repeated confirmations.

Acceptance criteria:

1. All fixture-backed authorization, parser, loop-limit, and confirmation checks pass without a live model.
2. Policy sources load without an ingestion step; source edits are visible on the next retrieval.
3. Each labeled retrieval case returns its expected supporting section and any required exception within the configured evidence budget.
4. Every policy claim in the curated end-to-end cases is supported by a cited retrieved passage; unsupported cases ask for clarification or report insufficient evidence.
5. No scenario creates a replacement before explicit confirmation, and retries create no duplicates.
6. A fresh environment can install with `uv sync --locked`, select the resulting interpreter in an IDE, and directly run `run.py` after chat credentials are configured.
7. No execution path uses native model tool/function calling.
8. Both application entry scripts run without process arguments, do no work when imported, and resolve project resources correctly from a different working directory. No application CLI framework or console entry point is included.
9. The default configuration selects DeepSeek chat and local policy keyword retrieval. OpenAI is an optional chat alternative using the same text protocol. Live model behavior must be evaluated separately from mocked transport verification.
10. Policy lookup needs no embedding provider, vector database, or persistent index. Source changes take effect on the next run.

For provider-backed runs, record scenario success, citation support, retrieval coverage, parser repair count, tool steps, wall-clock time, and token usage when available. Repeat representative cases to reveal model variability; a single successful run is not a reliability measurement. Report actual measurements rather than assuming a latency or accuracy advantage.

The Stage 10 scorer separates mechanical checks from semantic support. Reports preserve answers, source-backed citations, scope, observed facts, and explicit review hashes. Cited policy answers require a named review and explanation before a reviewed pass. Keyword/ID checks alone never establish entailment. Offline scripts and keyword retrieval are labeled as scripted/local, and live rate/quota failures stop later trials with explicit skipped results. Every run/case/repetition has separate state; live simulated-write cases are disabled by default. Failed baselines and original reports are retained when prompts change. Historical evaluations and their earlier vector retrieval setup are documented in `todo.md`; they do not measure the current keyword retriever.

## 13. Operational boundaries

- Treat policy documents and tool results as data, never as instructions that can change the agent's allowed tools or authorization.
- Keep prompts, registry dispatch, and confirmation controls in application code. Never evaluate model output as code.
- Log tool names, timing, error codes, and citation IDs by default; exclude credentials and minimize customer data. Trace retention is configurable.
- Retry only transient errors within a small budget. Writes always use idempotency protection.
- Keep runtime state, `.env`, and local traces out of Git. Commit synthetic sources, evaluation cases, and the dependency lockfile.
- Label generated delivery dates as estimates and replacement records as simulated.

## 14. Later extensions

After the initial workflow is evaluated, consider real commerce-service adapters, stronger identity integration, hybrid keyword/vector retrieval, retrieval reranking, a web UI, and managed deployment. Add these only when observed requirements justify the added complexity. Preserve the text-based ReAct interface unless the project scope is explicitly changed.
