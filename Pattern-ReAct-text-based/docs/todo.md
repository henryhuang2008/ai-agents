# Build checklist: text-based ReAct customer support

Design reference: [PROJECT_PLAN.md](PROJECT_PLAN.md).  
Created: 2026-12-07.  
Status: Stages 1–10 were completed as recorded below. The 2026-12-12 local retrieval simplification is implemented; tests were not run for that change. Live coverage reflects historical provider runs and does not establish current provider reliability.

Updated 2026-12-08: DeepSeek is the default chat provider. A blank key slot was added for the user, who subsequently supplied the key; only local configuration and mocked verification were performed, as recorded after Stage 10.

Updated 2026-12-12: At the user's request, the current implementation removes Chroma, hosted embeddings, and the policy indexing workflow. `get_return_policy` now loads the Markdown corpus locally and ranks eligible passages by keyword overlap. Stage 5–9 notes below document the earlier implementation and are retained as history; they do not describe the current retrieval stack.

Updated 2026-12-12: Removed the Groq adapter, settings, dependency, and current setup references. DeepSeek remains the default chat provider; OpenAI remains optional. Stage 1–10 records below preserve historical implementation details and do not describe current provider or retrieval configuration.

Use this file to track implementation. Check an item only after its deliverable exists and its completion check passes. Complete stages in order; credentials are needed only for live provider checks, not for writing the application or running the offline test suite.

## Project constraints

- Python 3.12, dependencies and virtual environment managed with `uv`.
- Run ordinary Python scripts through VS Code or another IDE. No application CLI, console entry point, argument parser, or interactive terminal menu.
- Text-based ReAct using `Action`, JSON `Action Input`, `Observation`, and `Final Answer`. No native tool calling or `bind_tools`.
- DeepSeek is the default chat provider through the project's Python LLM gateway. OpenAI is the only optional alternative.
- Use local keyword search over policy Markdown for RAG. Do not use a vector database, embedding API, or index build step.
- Use retrieved policy evidence for eligibility explanations; do not hardcode a separate return-eligibility rules engine.
- Use synthetic business data. Replacement creation is simulated and requires explicit customer confirmation.

## Stage 0 — Documentation and local settings

Deliverables: `docs/PROJECT_PLAN.md`, `docs/todo.md`, `.env.example`, `.env`, `.gitignore`.

- [x] Record the agreed architecture and project structure in `docs/PROJECT_PLAN.md`.
- [x] Create this staged implementation checklist.
- [x] Create `.env.example` with blank credentials and documented configuration defaults.
- [x] Create a local `.env` with the same initial settings for the user to edit.
- [x] Add ignore rules for local credentials, virtual environments, generated data, caches, and traces.
- [ ] User: review optional settings, especially model choice, request timeout, business timezone, and trace preference.

Completion check: documentation and templates are present. Leave credential-dependent checks pending until the user has configured the local environment. The settings files alone do not make the project runnable.

### Settings the user will edit

| Setting | Initial value | User action |
| --- | --- | --- |
| `LLM_PROVIDER` | `deepseek` | Keep for the current default workflow |
| `DEEPSEEK_API_KEY` | Empty | Enter the DeepSeek key locally; no live check requested |
| `DEEPSEEK_MODEL` | `deepseek-flash` | Configurable; current official API default documented 2026-12-08 |
| `DEEPSEEK_BASE_URL` | `https://api.deepseek.com` | Default API endpoint |
| `BUSINESS_TIMEZONE` | `Asia/Shanghai` | Change only if the demo business uses another timezone |
| `LLM_TIMEOUT_SECONDS` | `60` | Adjust if needed |
| `LLM_MAX_RETRIES` | `2` | Number of transient retries after the initial attempt |
| `MAX_AGENT_STEPS` | `8` | Maximum executed tool actions per customer turn |
| `TRACE_ENABLED` | `false` | Enable when inspecting redacted tool traces |
| `OPENAI_API_KEY`, `OPENAI_MODEL` | Empty | Fill only if selecting optional OpenAI services |
| `OPENAI_BASE_URL` | Empty | Leave empty to use the OpenAI adapter's normal endpoint |

Only the selected chat provider's key/model are needed for live chat. Policy retrieval is local and needs no provider key or network request. Never paste credentials into documentation, evaluation reports, or traces.

## Stage 1 — Python package and IDE foundation

Depends on: the agreed design in Stage 0. User credentials are not required.

Deliverables: `pyproject.toml`, `.python-version`, `uv.lock`, `src/react_support/__init__.py`, script skeletons, `.vscode/settings.json`, `.vscode/launch.json`.

- [x] Create the Python 3.12 package using the `src/react_support/` layout.
- [x] Configure a build backend and editable installation through `uv`; package imports must work without modifying `sys.path`.
- [x] Add default dependencies: `langchain-core`, `langchain-groq`, `httpx`, `langchain-chroma`, `langchain-text-splitters`, `pydantic`, and `pydantic-settings`. Bailian uses a lightweight adapter over its documented OpenAI-compatible embeddings endpoint; do not add local embedding-model dependencies.
- [x] Add `langchain-openai` under the optional `openai` dependency extra rather than the default installation.
- [x] Add `pytest` and Ruff as development dependencies and configure their project settings.
- [x] Resolve compatible versions, generate `uv.lock`, and synchronize the environment.
- [x] Create thin `run.py`, `ingest_policies.py`, and `evaluate.py` skeletons with `main()` and `if __name__ == "__main__":` guards.
- [x] Configure VS Code debug launches for all three scripts using the selected `.venv` interpreter; no shell wrapper or required process arguments.
- [x] Configure pytest discovery in the IDE. Document equivalent interpreter/script settings for other IDEs.

Completion check: the IDE can import `react_support` and debug each script skeleton. Importing the scripts performs no network requests, model downloads, indexing, or replacement writes. Application behavior is added in later stages.

### Stage 1 verification record

- Python 3.12.10 environment synchronized from `uv.lock` with an editable package install.
- Package import and all three scripts verified from a different working directory.
- Entry-script imports produce no output and do not load provider or indexing libraries.
- Default Groq, Chroma, text splitting, HTTP, and settings integrations import successfully.
- OpenAI integration, `langchain-huggingface`, `sentence-transformers`, and PyTorch are absent from the default environment.
- VS Code configuration JSON validated; interpreter selection and interactive breakpoint debugging can be performed in the user's IDE.
- Ruff lint and format checks pass; offline lockfile consistency check passes.
- No live provider calls were made, and the user's `.env` was not modified. No behavior tests exist yet; they begin in Stage 2.

## Stage 2 — Typed settings and shared contracts

Depends on: Stage 1.

Deliverables: `config.py`, `llm/schemas.py`, `tools/schemas.py`, and initial state/result models.

- [x] Implement typed settings that load the project-root `.env`, with real environment variables taking precedence.
- [x] Treat blank optional fields as unset; do not pass an empty `OPENAI_BASE_URL` to a provider client. Require a matching `DASHSCOPE_BASE_URL` only when initializing Bailian embeddings.
- [x] Resolve relative data paths against the project root so IDE working-directory changes do not break execution.
- [x] Separate general settings parsing from service validation: ingestion must not require a chat key, and unused OpenAI settings must not be required.
- [x] Validate provider names and positive timeout/step limits; allow a zero retry budget.
- [x] Define provider-neutral chat messages and `ChatResult` with text, provider, model, and optional usage/timing metadata.
- [x] Define the shared tool envelope: success data or a typed error with code, safe message, and retryability.
- [x] Define typed order, item, inventory, delivery estimate, policy citation, session response, proposal, and confirmation models.
- [x] Inject a clock and timezone into date-sensitive services; use fixed dates in tests.
- [x] Add focused tests for selected-service validation, defaults, blank optionals, and resource paths from a different working directory.

Completion check: settings and contracts can be exercised with fake data and no credentials; errors identify the missing setting without printing secret values.

### Stage 2 verification record

- Implemented explicit project-root settings loading with environment overrides, blank optional normalization, and service-specific validation.
- Credentials are excluded from settings representation/serialization; displayed validation messages omit raw inputs.
- Added typed text-only chat, tool envelope, order/inventory/delivery, cited evidence, session/proposal/confirmation, and simulated replacement contracts.
- Added timezone-aware UTC timestamps and injectable system/fixed/business clocks; declared Windows timezone data as a direct dependency and synchronized the locked environment.
- All 75 offline tests pass, including configuration precedence, independent service requirements, invalid endpoints, secret handling, data invariants, verbatim evidence, and midnight/daylight-saving boundaries.
- Ruff lint/format and offline lockfile checks pass. Import smoke checks from a different working directory confirm no .env reads, provider imports, or network connections.
- The user's .env was not read or modified by verification. No live API calls, gateway adapters, business tools, or ingestion pipeline were implemented in this stage.

## Stage 3 — LLM gateway and provider adapters

Depends on: Stage 2. Live provider checks wait until Stage 9.

Deliverables: `llm/gateway.py`, `llm/providers/groq.py`, `llm/providers/openai.py`, and a fake gateway in test support.

- [x] Expose `generate(messages) -> ChatResult` as the agent's single chat generation interface.
- [x] Route `LLM_PROVIDER=groq` to a `ChatGroq` adapter configured with `GROQ_API_KEY` and `GROQ_MODEL`.
- [x] Route explicitly selected `LLM_PROVIDER=openai` to a `ChatOpenAI` adapter configured with its own settings.
- [x] Import optional OpenAI integrations lazily and explain how to install the extra if selected but unavailable.
- [x] Validate credentials only when constructing or using the selected live service. Use dependency injection for fake clients in tests.
- [x] Normalize provider responses, optional token usage, and error categories.
- [x] Put bounded transient retries in one layer; disable overlapping adapter retries where supported. Do not retry authentication or invalid-model errors as transient failures.
- [x] Apply request timeouts and return safe, actionable failures to the runner.
- [x] Do not silently fall back from Groq to OpenAI.
- [x] Test adapter selection, normalized results/errors, retry limits, and default operation without the OpenAI integration installed.

Completion check: a fake gateway drives deterministic responses through the shared interface. The gateway sends ordinary text messages and never attaches native tool schemas.

### Stage 3 verification record

- Added the `ChatGateway` protocol, `create_gateway(settings)` factory, and synchronous `LLMGateway.generate(messages)` implementation.
- Groq is the default; OpenAI has a lazy optional adapter. Both use ordinary chat completion messages with streaming and SDK retries disabled. No native tool schemas, structured-output schemas, or automatic provider fallback are configured.
- Normalized text/usage/model/request metadata, safe error categories, attempt counts on failures, and total elapsed time. Provider bodies/headers and reasoning metadata are not exposed in gateway results/errors.
- Added bounded retries with capped exponential backoff, selected-service configuration checks, a deterministic fake gateway, scripted clients, and real SDK integration tests backed by in-memory HTTP responses.
- With the optional OpenAI integration temporarily installed: all 125 tests passed, including both SDK request paths, actual timeout forwarding, and gateway-only retries. No live API requests were made.
- Restored the default environment without the OpenAI integration/SDK: 124 tests passed and the optional OpenAI SDK integration test skipped as intended. Fake-client OpenAI tests still passed.
- Ruff lint/format and offline lockfile consistency checks passed. A fresh-process check from another working directory confirmed lazy provider imports and successful default Groq construction without OpenAI, .env reads, or provider connections.
- The user's .env was not read or modified. Live provider/key validation remains deferred to Stage 9; entry scripts remain placeholders until application assembly.

## Stage 4 — Synthetic business data and read-only tools

Depends on: Stage 2; can be developed without live providers.

Deliverables: `data/fixtures/`, `services/repositories.py`, read-only tool implementations, and `tools/registry.py`.

- [x] Create synthetic customer orders with ownership, order/item IDs, category, region, purchase date, and delivery date.
- [x] Create inventory and delivery-estimate fixtures with both available and unavailable replacement products.
- [x] Include scenarios for a recent defective item, an older order, multiple items, an unauthorized order, and missing data.
- [x] Implement repository interfaces with fixture-backed adapters.
- [x] Implement `get_order(order_id)`, `check_inventory(product_id)`, and `estimate_delivery(product_id, region)`.
- [x] Supply the fixture customer identity from trusted script/session configuration; never accept model claims of identity as authorization.
- [x] Implement an explicit tool registry and Pydantic argument validation. Unknown tools must fail without execution.
- [x] Return structured observations and clear error codes. Label delivery outputs as estimates.
- [x] Test ownership checks, item resolution, missing data, and unavailable stock.

Completion check: read-only tools can be called directly from Python using fixture data and no model. Access to another customer's order is denied.

### Stage 4 verification record

- Added eight synthetic orders, stock fixtures, and regional calendar-day delivery rules, covering recent/older purchases, multiple items, another customer, missing stock, an earlier policy-version case, and an undelivered order.
- Implemented typed repository protocols and explicitly loaded, validated fixture adapters. Duplicate identities and malformed files are rejected; relative/default fixture paths resolve against the project root.
- Added trusted customer context, order ownership checks, and reusable authorized item selection. Model-supplied identity fields are rejected by argument validation.
- Implemented read-only order lookup, inventory checks, and labeled delivery estimates. Zero stock is distinguished from missing data; unavailable stock or unsupported delivery data never produces invented dates.
- Added an explicit tool registry with locally validated arguments, prompt descriptions, unknown-tool rejection, and safe JSON observation envelopes. No native tool binding, policy eligibility rules, reservation, or replacement write was introduced.
- Default suite: 180 tests passed; one optional OpenAI SDK integration test skipped as intended. Coverage includes customer separation, item selection, malformed/duplicate fixtures, invalid arguments, tool errors, timezone boundaries, and unchanged fixture hashes after a complete read workflow.
- Ruff lint/format and offline lockfile checks passed. The README Python example also ran from another working directory without .env access, provider imports, network connections, or file writes.
- No API keys were needed, and the user's .env was neither read nor modified. Entry scripts remain placeholders; the README documents direct Python use of the new tools.

## Stage 5 — Policy corpus, embeddings, and ingestion

Depends on: Stages 2 and 4.

Deliverables: `data/policies/`, `rag/embeddings.py`, `rag/schemas.py`, `rag/ingest.py`, `rag/store.py`, and working `ingest_policies.py`.

- [x] Write synthetic Markdown policies for general returns, defective goods, replacements, regional/category exceptions, and policy version changes.
- [x] Include document metadata for identity, title, version, region, category, date basis, effective dates, and declared exception precedence.
- [x] Add policy examples that clearly answer the fixture scenarios; do not encode their return windows in application eligibility code.
- [x] Implement a LangChain `Embeddings` adapter over Bailian's OpenAI-compatible endpoint using `httpx`, the configured key, and matching base URL. Keep OpenAI embeddings as a separately selected, lazily imported option.
- [x] Use `text-embedding-v4` with 1,024 dimensions by default. Batch within the model's documented limit (initially at most ten inputs), preserve output ordering, check vector dimensions, and apply bounded timeout/retry handling.
- [x] Make no embedding requests during module import. There is no local embedding model to download.
- [x] Validate metadata and split documents by headings/paragraphs, starting around 600 tokens per chunk with 100 tokens of overlap.
- [x] Create stable chunk IDs and preserve verbatim text, headings, source references, and exception relationships.
- [x] Persist vectors and metadata in `.local/chroma/`.
- [x] Record corpus hashes, embedding provider/endpoint/model/dimension, and splitting settings in an index manifest. Exclude API keys.
- [x] Make unchanged re-ingestion idempotent; explicit rebuilds remove superseded chunks from the intended collection.
- [x] Finish `ingest_policies.py` with editable settings, readable results, and no command-line arguments or chat-key requirement.
- [x] Test document validation, stable IDs, duplicate prevention, and stale/incompatible manifests with deterministic embedding stubs.

Completion check: offline tests with stub embeddings produce a reusable index and prevent duplicates. After Bailian settings are supplied, IDE Run/Debug on `ingest_policies.py` creates a real index without Groq or OpenAI keys; defer that live check to Stage 9 if settings are not yet available. No local model download is needed.

### Stage 5 verification record

- Added six synthetic policy documents: historical/current general versions, defective audio, Singapore/category exceptions, and replacement-process guidance. Default ingestion produces 18 citable chunks; eligibility windows remain in source text, not code.
- Implemented validated JSON-front-matter metadata, unique identities/headings, resolvable relationships, override-cycle checks, stable chunk IDs, and verbatim passages. Download-free approximate token splitting records its algorithm/settings in the manifest.
- Added LangChain-compatible hosted embeddings: default Bailian HTTP adapter plus lazy optional OpenAI integration, ten-input batching, response-index ordering, dimension/finite-value checks, independent timeouts, and bounded single-layer retries.
- Implemented real persistent Chroma storage with explicit vectors, disabled default embeddings/telemetry, key-free manifests, writer locks, and atomic generation activation. Unchanged runs skip embedding requests; incompatible changes require an explicit rebuild.
- Verified old-index preservation after embedding/publication failures, safe handling of temporary cleanup errors, superseded-chunk cleanup without deleting unrelated collections, source changes during ingestion, corrupted persistence rejection, and concurrent calls building only once. Explicit client cleanup passes Windows file-handle tests.
- ingest_policies.py now runs directly through IDE Run/Debug with an editable REBUILD_INDEX flag, safe failure messages, and no process arguments. Import checks confirm no .env reads, network requests, index creation, or provider/Chroma clients during import.
- Final default environment: 257 tests passed; two optional OpenAI SDK tests skipped as intended. Both optional chat/embedding SDK paths were also verified successfully with the extra temporarily installed; that environment's full suite passed 258 tests before the final cleanup regression was added. The default environment has been restored.
- Ruff lint/format and offline lockfile checks passed. README, project plan, and .env.example document settings, source format, index lifecycle, and IDE execution.
- No live provider calls were made, no fake production index was written, and the user's .env was not read or modified. Tests use fake identities/temporary indexes; live Bailian ingestion remains deferred to the user or Stage 9.

## Stage 6 — Policy retrieval and cited observations

Depends on: Stages 4 and 5.

Deliverables: `rag/retrieval.py`, `tools/policies.py`, and `evals/retrieval_cases.json`.

- [x] Implement `get_return_policy(order_id, item_id, question)`.
- [x] Resolve order ownership, category, region, and relevant dates from repositories, not model-supplied policy filters.
- [x] Filter applicable versions and include general policies plus relevant exceptions before semantic retrieval.
- [x] Start with eight search candidates and up to four returned excerpts; include referenced supporting sections when needed.
- [x] Return verbatim passages with stable citation IDs, title, section, source path, version, and effective dates.
- [x] Return explicit statuses for found, missing, insufficient, or conflicting evidence. Do not report vector similarity as a confidence percentage.
- [x] Detect a missing/stale/incompatible index before issuing a query embedding request; tell the user to run `ingest_policies.py` rather than rebuilding silently.
- [x] Create labeled retrieval cases with expected clauses and exceptions. Tune retrieval against these cases rather than intuition alone.
- [x] Test region/version selection, absent evidence, policy conflicts, citation provenance, and embedding configuration mismatches.

Completion check: each initial retrieval scenario returns the supporting clause and required exceptions within the evidence budget. Selecting another chat provider does not invalidate an unchanged embedding index.

### Stage 6 verification record

- Added PolicyRetriever, bounded evidence bundling, typed retrieval context/status/conflict contracts, and the get_return_policy tool. A configured retriever adds the fourth read-only tool to a per-customer registry; the basic three-tool registry remains available.
- Ownership and explicit item selection precede index access. Scope/version filtering uses trusted order region/category, local purchase/delivery dates, request date, and metadata date basis; model-supplied selectors cannot override them.
- Shared ingestion/retrieval signature preflight validates source and vector persistence before query embeddings. Missing/stale/incompatible indexes, altered filter facets, identity mismatches, and source changes during search produce safe failures without silent rebuilding.
- Implemented eight-candidate semantic search and four-excerpt/16,000-character default budgets. Required section references and applicable exceptions remain together; incomplete required sections are reported as insufficient. Quotes retain exact whitespace through the JSON tool registry.
- Added no-applicable/insufficient/conflicting statuses and structural conflict detection for explicit conflicts or unresolved overlapping versions. Unannotated semantic contradictions still require answer-level review; no eligibility rules or automatic approvals were added.
- Added eight labeled retrieval scenarios in evals/retrieval_cases.json. All eight meet expected clause/exception coverage and citation provenance with offline lexical embeddings. This validates retrieval machinery, not live Bailian ranking quality.
- Final suite: 305 tests passed, with two optional OpenAI SDK tests skipped as intended. Checks cover authorization, scope forgery, local version boundaries, missing delivery basis, no applicable scope, cutoff/budget behavior, conflict evidence, malicious-looking source text as data, metadata tampering, and source/embedding failures.
- Ruff lint/format and offline lockfile checks passed. Fresh-process setup/unauthorized lookup from another directory performs no .env reads, provider connections, Chroma-client initialization, or index writes.
- Verified unchanged fingerprints for the ordinary Stage 5 corpus. Empty conflict metadata and retrieval-only tuning do not require rebuilding; changed policy files/declarations still do. The user's .env was not read or modified, and no live API calls were made. Live relevance/cutoff calibration remains Stage 9 work.

## Stage 7 — Text-based ReAct parser and runner

Depends on: Stages 3, 4, and 6.

Deliverables: `agent/parser.py`, `agent/prompts.py`, `agent/runner.py`, and `agent/state.py`.

- [x] Define the text protocol and include tool names, argument descriptions, and format examples in the prompt.
- [x] Parse exactly one `Action` plus JSON `Action Input`, or one `Final Answer`; reject ambiguous/multiple actions and unknown tools.
- [x] Keep private reasoning out of required output. Trace actions, observations, citations, errors, and timings.
- [x] Build messages from trusted instructions, customer messages, bounded history, and retrieved evidence.
- [x] Call the gateway, validate parsed arguments, dispatch a tool, append its observation, and repeat until the turn ends.
- [x] Add bounded format repair and a total repair budget, eight-action default step limit, tool/model timeouts, and observation/history size limits.
- [x] Treat policy passages and tool results as untrusted data rather than executable instructions.
- [x] Require policy claims to cite supplied evidence and check citation IDs against the current evidence set.
- [x] Return an honest uncertainty or clarification response when the evidence cannot support an answer. Do not invent eligibility or successful operations.
- [x] Test complete fake-gateway trajectories: success, bad JSON, unknown tool, missing evidence, fake citations, tool errors, and loop exhaustion.

Completion check: a fake-gateway conversation retrieves an authorized order, cites policy, checks stock/delivery, and offers to prepare a simulated replacement. Trusted persisted proposals and confirmations are added in Stage 8. No native model tools are used and no replacement is created yet.

### Stage 7 verification record

- Implemented the strict text parser, tool-schema prompt, and explicit gateway/action/observation loop. Only explicitly declared read-only tools can run; no native tool calling or private reasoning output is required or retained.
- Added current-turn authorized facts and citation checks, safe clarification/uncertainty responses, and replacement-offer prerequisites. Policy paragraphs must cite the current evidence; structural checks do not prove semantic entailment or model date arithmetic.
- Added bounded repairs, executed steps, repeated actions, model output, observations, and conversation history. SDK transport timeouts and synchronous boundary budgets discard late results; arbitrary Python callbacks cannot be interrupted mid-call.
- Optional traces contain actions, observations, citation data, safe errors, usage, and timings without raw model output. Completed conversation history is bounded; trusted pending state is preserved independently. Concurrent calls on the same session are rejected safely.
- Verified a four-tool workflow against real local Chroma retrieval with fake embeddings and a scripted gateway: authorized order, cited policy, stock, delivery estimate, and a narrative offer. It does not create a proposal record, confirmation, reservation, or replacement write.
- Full offline suite: 374 tests passed, with two optional OpenAI SDK tests skipped. The final workflow example also passed both targeted integration tests. Coverage includes malformed/ambiguous output, fake or stale citations, forged observations, missing/conflicting evidence, tool/model errors, budget exhaustion, late results, and offer prerequisites.
- Ruff lint/format and offline lockfile checks passed. Fresh-process construction from another working directory performed no .env reads, provider/Chroma initialization, network connections, or file writes.
- The user's .env was not read or modified, and no live API calls were made. Persisted proposals and simulated transactions remain Stage 8 work; live model quality and protocol adherence remain Stage 9 checks.

## Stage 8 — Confirmations and simulated replacements

Depends on: Stage 7.

Deliverables: `services/confirmations.py`, `services/transactions.py`, `tools/replacements.py`, and SQLite state schema.

- [x] Create trusted pending proposals containing customer/order/item identity, proposed operation, evidence references, estimate, timestamps, and expiry.
- [x] Surface the specific proposal in the session response and ask the customer to confirm it.
- [x] Bind a subsequent explicit customer confirmation to the current proposal in application code. Clarify ambiguous replies; never let model text mint confirmation records.
- [x] Implement `create_replacement(order_id, item_id, confirmation_id)` against trusted stored state.
- [x] Validate ownership, proposal match, expiry, evidence availability, and confirmation status. These are transaction controls, not a hardcoded policy engine.
- [x] Recheck inventory before committing; changes to the proposed operation require new confirmation.
- [x] Use SQLite transactions and idempotency keys so retries return the same replacement rather than creating another.
- [x] Persist synthetic stock reservations/decrements with the replacement transaction, using fixture stock as the initial state. Prevent concurrent simulated requests from consuming the same last item.
- [x] Return a clearly simulated replacement ID and result. Do not invoke real commerce or shipping APIs.
- [x] Test missing, forged, expired, consumed, ambiguous, and mismatched confirmations, stock changes, and repeated/concurrent submissions.

Completion check: an explicit follow-up confirmation creates exactly one simulated replacement. No confirmation means no write; the same operation cannot be duplicated by retrying or rerunning a script.

### Stage 8 verification record

- Implemented `ConfirmationService`, `StateStore`, `ReplacementService`, the typed replacement write tool, and optional runner integration. Explicit initialization creates a versioned SQLite schema for customer-bound sessions, proposals, confirmations, replacement results, and stock. Reinitialization never replenishes stock or deletes prior records.
- Validated ReAct offers now produce persisted, expiring proposals when the confirmation service is enabled. Responses include the exact order/item/product, full item quantity, citations, delivery estimate, expiry, and confirmation/cancellation message strings. Proposals do not reserve stock or create replacements.
- Only a subsequent exact customer message `confirm PROP-…` can mint a confirmation. Bare acknowledgments ask for clarification; another new request supersedes the old proposal. The write is routed by trusted application code before model generation. Write tools remain outside the model's text-action allowlist; no native tool calling was introduced.
- Confirmation and commit validate trusted customer/session ownership, current proposal, quantity, expiry, source-backed evidence, and estimate. Source/index/scope/completeness validation uses the current local corpus and index without extra hosted embeddings. The model still interprets semantic policy eligibility; no separate return-window rules engine was added.
- SQLite `BEGIN IMMEDIATE`, unique keys, conditional full-quantity stock decrements, and atomic confirmation consumption prevent overselling or duplicate writes. Retries after restart or expiry return the existing committed result. A stable customer/order/item operation key also rejects duplicate proposals for an already replaced item; the initial simulation permits one full-quantity replacement per order item.
- Added 50 offline test cases. Verified real local-RAG proposal/confirmation flow, forged/ambiguous/missing/expired/consumed/mismatched confirmations, customer/session separation, cancellation/supersession, changed evidence/date/estimate/ownership/quantity, expiry during validation, transaction rollback, corrupted-state errors, restart persistence, concurrent retries, and competition for the last unit.
- Full suite: 424 tests passed, with two optional OpenAI SDK tests skipped. Ruff lint/format and offline lockfile checks passed. A fresh-process check from another working directory confirmed imports and passive construction perform no .env reads, SQLite connections, provider/Chroma initialization, network requests, or file writes.
- README and project plan document Python/IDE wiring, explicit customer reply strings, session resumption, state retention, clean independent demo paths, and simulation boundaries. The user's .env was not read or modified; no live provider or commerce calls were made. `run.py` assembly and live Groq/Bailian verification remain Stage 9 work.

## Stage 9 — Application assembly, IDE demo, and user keys

Depends on: Stages 0–8. This stage requires the user's live Groq settings and Bailian embedding settings. Earlier stages can use fake providers.

Deliverables: `app.py`, completed `run.py`, working IDE configurations, and a successful live Groq demonstration.

- [x] Implement the application factory and inject settings, clock, repositories, retrieval, gateway, tools, and runner.
- [x] Expose `create_session(customer_id=...)` and `session.handle_message(message)` with a typed response.
- [x] Complete `run.py` with editable customer ID, a list of customer messages, and optional redacted trace output.
- [x] Default to one message that stops at the answer/proposal. Require an explicitly added follow-up customer message to demonstrate confirmation; do not auto-confirm.
- [x] Check that the user has set `GROQ_API_KEY` and a current `GROQ_MODEL`, without displaying the key.
- [x] Check Bailian key/endpoint/model/dimensions without displaying credentials; verify ingestion and query embeddings against the same configuration.
- [x] Configure the `uv` interpreter/IDE launches and verify ingestion and support-script execution with that interpreter. Interactive IDE selection/F5 remains a user step, as requested.
- [x] Verify a live Groq response follows the text action protocol and supports its policy claims with retrieved passages.
- [x] Exercise missing credentials, unavailable models, rate limits, and timeouts through controlled tests or mocks; report real live errors clearly if encountered.
- [x] Verify all script imports have no execution side effects and resource paths work with a different IDE working directory.
- [x] If the user elects to use OpenAI, install the optional extra and verify the same script through configuration changes only. Otherwise record the live OpenAI check as not run.

Completion check: IDE execution supports the full customer scenario with Groq chat and Bailian RAG, requiring no OpenAI key, native tool calling, or application terminal commands.

### Stage 9 implementation and verification record

- Implemented `create_app()` and `SupportApplication.create_session(customer_id=..., session_id=None)`. The factory supports injected settings, clock, gateway, embeddings, retriever, business repositories, stock seed, and initialized state store. It checks the existing policy index before creating normal application state and never ingests/rebuilds automatically.
- Inventory reads use the persistent ledger. Repeated requests for a session ID reuse the in-memory runner and its turn lock; restarted application instances resume stored proposals and confirmations without inventing conversation history. Customer identity is checked in memory and in SQLite.
- Completed `run.py` with editable `CUSTOMER_ID`, `CUSTOMER_MESSAGES`, `RESUME_SESSION_ID`, and `SHOW_TRACE`. The one-message default stops at the offer/proposal. Follow-up confirmations must be explicitly supplied as customer messages; no automatic confirmation exists. The script prints safe status/error details and an optional trace summary without arguments, raw observations, provider bodies, or private model output.
- Added safe typed response errors independent of tracing. Controlled SDK failures pass authentication, invalid-model, rate-limit, and timeout classifications through the assembled application. Script validation errors list field names without echoing secret inputs; a failed response exits nonzero.
- Added 29 offline cases covering real local Chroma/SQLite application assembly, end-to-end scripted offer/confirmation, resumed state and stock, session ownership, invalid resume IDs, missing keys, stale/missing/mismatched indexes, custom dependency injection, script defaults, explicit replies, trace omission, foreign-working-directory execution, single-system-message context, rejected native generation, and bounded numeric provider cooldowns.
- Full offline suite: 453 passed, two optional OpenAI SDK tests skipped. Ruff lint/format and offline lockfile checks pass. Fresh-interpreter audits of all three script imports and the application module detect no .env access, SQLite connections, provider/Chroma clients, file writes, or network connections. VS Code launches validate as ordinary Python scripts with no process arguments and the uv environment default; extension recommendations are included. Interactive interpreter selection and breakpoints have not been automated.
- Initial configuration checks found missing model/endpoint settings and an unsupported embedding provider. The user updated the local settings and reported ready. Both keys were used without displaying them. A Groq model-list request authenticated successfully after enabling the authorized network access; the restricted-network attempt had timed out.
- The user-selected Groq `openai/gpt-oss-20b` accepted a minimal chat request but repeatedly attempted native tool output on the full prompt. Groq rejected those generations; no native tools executed. Added clearer literal-text instructions, one combined trusted system message, a constrained prose/citation final-answer template, and a safe permanent error for native-generation rejection. Citation/fact checks were preserved.
- Live Bailian ingestion with `text-embedding-v4`, 1,024 dimensions, and the configured matching endpoint built six documents / 18 chunks. Live query embeddings retrieved applicable CN/audio policy evidence from that same index; no fake vectors were written to the normal index.
- A live `run.main()` demonstration using a temporary Groq `qwen/qwen3.8-27b` setting and trace summary completed all four text actions, returned a supported policy answer and estimated 2026-12-09–2026-12-11 delivery, and persisted an unconfirmed proposal. It finished `answered` with zero format repairs. Reviewed the cited defective-audio window and stock/confirmation clauses against the authorized order, stock, and estimate. This verifies the initial scenario, not general model reliability or semantic entailment.
- Updated only `GROQ_MODEL` in the user's .env to that verified Qwen model. A byte comparison confirmed all other content, including keys and endpoint settings, remained unchanged. The template records the tested model; the runtime never silently switches models or providers.
- Observed live Groq rate limiting during repeated probes. The gateway now honors valid numeric `Retry-After` / `retry-after-ms` delays, capped at 60 seconds per wait, within its existing retry count. A later direct `run.py` repeat completed all four tools but hit the rate/quota limit before its final answer and exited safely after bounded retries. Interactive IDE execution and repeat-run reliability remain practical checks for the user/Stage 10; no claim that every run will succeed is made.
- Final local state audit found no confirmations or replacements and unchanged stock (HP-001: 12, HP-PRO-002: 3, USB-001: 0). The successful demonstration left an expiring, unconfirmed proposal. No real commerce, payment, or shipping request was made. Live OpenAI verification was not run because it was not requested; the optional extra remains absent.

## Stage 10 — Evaluation, documentation, and handoff

Depends on: Stage 9 for live results; offline scenario work can start earlier.

Deliverables: `evaluation/runner.py`, `evaluation/scoring.py`, `evals/support_scenarios.json`, completed `evaluate.py`, and `README.md`.

- [x] Build a curated multi-turn suite covering eligible and ineligible requests, exceptions, policy versions, missing evidence, unavailable stock, and confirmations.
- [x] Add failure scenarios for malformed actions, prompt-injection-like evidence, unauthorized orders, timeouts, and duplicate write attempts.
- [x] Keep fake-gateway and deterministic-embedding tests offline; separate them from explicitly run live evaluations.
- [x] Complete `evaluate.py` with editable scenario/report settings and no required process arguments. Keep evaluation databases and output separate from the demo state.
- [x] Record provider/model, embedding/index version, scenario result, citation support, retrieval coverage, repairs, steps, latency, and token usage when available.
- [x] Review whether citations support the actual policy claims; checking citation IDs alone is insufficient.
- [x] Repeat representative live cases to expose variability. Clearly label mocked versus live results and any checks not run.
- [x] Run relevant unit/integration checks, linting, and formatting. Use the IDE's test runner for normal developer execution.
- [x] Document environment installation, editable `.env` settings, IDE interpreter selection, ingestion, script execution, confirmation examples, and rebuilding indexes.
- [x] Document local state retention, explicit demo reset procedure, provider errors, and optional OpenAI setup. Never delete/rebuild state automatically on import.
- [x] Confirm runtime artifacts and credentials remain ignored; document simulation boundaries and remaining limitations.
- [x] Update this checklist based on observed completion and summarize any remaining work.

Completion check: another developer can follow the README, configure their key locally, build the index, run/debug the Python scripts, and reproduce the evaluated support scenario.

### Stage 10 verification record

- Implemented `evaluation/runner.py`, `scoring.py`, `schemas.py`, and `offline.py`, plus 22 curated scenarios / 27 explicit customer turns. The default `evaluate.py` Run/Debug path is offline, reads no .env, makes no provider requests, and needs no process arguments. Hosted mode requires explicit case IDs; live simulated confirmation writes are disabled by default.
- Each run uses a unique `.local/evaluations/<run-id>/` directory. Each case/repetition has separate SQLite state; offline Chroma indexes use a distinct fake identity. Conflict/injection policy edits remain in private copies. Live mode reuses the compatible hosted index for queries without rebuilding. There is no automatic deletion, stock reset, or demo-state reuse.
- Reports contain outcomes, failures/skips, expected checks, canonical quoted evidence, trusted scope/facts, retrieval coverage, citation provenance, repairs, steps, latency, actual model metadata, optional usage, embedding/index/source versions, and prompt/suite fingerprints where captured. Unknown usage stays null. Model-call counts are gateway generations, not separately counted transport retries. Answer-pattern checks are diagnostic and can miss equivalent wording.
- Policy answers initially remain `needs_review`. Separate review files bind the run/case/turn and a recomputed hash of the actual answer, citations, retrieval evidence, scope, and facts. Reviews include a named reviewer, verdict, and explanation. Stale/edited/duplicate/unknown reviews are rejected, and a support verdict cannot override a mechanical failure or missing follow-up. Original reports are preserved alongside reviewed outputs.
- Final offline suite: all 22 scenarios passed after explicit evidence review of the ten policy-answer cases (12 control cases passed without policy review). The scripted model/lexical vectors exercise real application, retrieval and transaction behavior; this is not a live-model accuracy score. Only the explicit confirmation fixture creates a simulated replacement, and its repeated submission returns the same ID/decrement in its private ledger.
- Initial live offer evaluation reached a Groq rate/quota failure after three tools. It was recorded as failed, and the remaining three planned trials were explicitly skipped. A later repeated baseline completed two older-order cases and two historical-version cases; it exposed contradictory replacement offers after policy denial, plus one strict-wording false negative for an otherwise supported explanation. Failed baselines and review notes were retained.
- Tightened the text prompt so found evidence is not treated as eligibility, unsupported requests get only a cited explanation, and the replacement-offer layout applies only to supported requests. No return-window rules or separate eligibility engine were added. The same unchanged evaluation expectations were rerun: both older-order trials and both historical-version trials passed mechanical checks and manual semantic review, with no pending proposals, confirmations, or replacements. Older-order trials still made four read calls; they took about 53.6/54.2 seconds including provider delays. Historical trials used two calls and about 3.6/4.6 seconds. These four trials establish limited regression coverage, not general reliability.
- Added 27 focused evaluation tests, including isolation, repeated independent state, source-quote forgery, current-evidence invalidation, honest semantic-review status, stale-review binding, no mechanical override, live write disabling, stop/skip on rate limits, output-path separation, UTF-8 reports, and foreign-working-directory offline execution.
- Final full suite: **480 passed, 2 optional OpenAI SDK tests skipped**. Ruff lint/format and offline lockfile consistency checks passed. Existing fresh-import audits still pass for all three scripts. VS Code launches continue to use ordinary scripts and the uv environment; interactive IDE clicking/breakpoints were not automated.
- Final SHA-256 comparisons verified byte-for-byte unchanged .env, demo SQLite state, and demo index manifest throughout Stage 10. Demo stock remains HP-001=12, HP-PRO-002=3, USB-001=0, with no demo confirmations or replacements. Evaluation artifacts and credentials remain covered by `.local/` and `.env` ignore rules. No real commerce, shipping, or payment API was called.

| Artifact | Location under `.local/evaluations/` | Result |
| --- | --- | --- |
| Final reviewed offline run | `20261207T114616Z-7721c1ccd845/report.reviewed.json` | 22 passed; scripted model and fake lexical embeddings |
| Initial live quota-limited run | `20261207T113208Z-bbff09dca4ad/report.json` | 1 failed on rate/quota; 3 not run |
| Reviewed live baseline | `20261207T113658Z-aa5bc43054e2/report.reviewed.json` | 1 passed; 2 contradictory-offer failures; 1 literal-anchor false negative |
| Reviewed live prompt regression | `20261207T114325Z-70c540edad0d/report.reviewed.json` | 4 passed across 2 cases, each repeated twice |

Each reviewed run also has `report.reviewed.md`, `reviews.codex.json`, and its original report. Early baseline artifacts predate some optional report fields; uncaptured metadata remains null rather than being invented.

Remaining limits: live OpenAI, live confirmation writes, live injected-policy robustness, the full 22-case hosted suite, and calibrated Bailian cutoff/reranking were not run. The eligible live offer was demonstrated in Stage 9; its Stage 10 repeat was quota-limited. Offline expiry/concurrency coverage remains in the transaction tests, since the evaluation clock is fixed. Future model/prompt changes should rerun selected live cases and inspect semantic reviews. Do not treat all scripted passes or four live regression passes as a production readiness claim.

## Provider update — DeepSeek default (2026-12-08)

- Added `llm/providers/deepseek.py` using the existing HTTP transport and shared LangChain text normalization. DeepSeek needs no optional OpenAI SDK or new dependency. The client uses ordinary `/chat/completions` requests with thinking disabled and streaming off; native/provider-executed tool output and incomplete responses are rejected, and reasoning content is omitted.
- Set typed settings and `.env.example` to `LLM_PROVIDER=deepseek`, `DEEPSEEK_MODEL=deepseek-flash`, and `DEEPSEEK_BASE_URL=https://api.deepseek.com`, based on the official documentation read on 2026-12-08. Added a blank `DEEPSEEK_API_KEY` locally as requested. Preserved existing Groq/OpenAI credentials, Bailian settings, demo data, and the user's trace preference. The user subsequently supplied the key and local selected-service validation passed; no live DeepSeek check was requested or performed.
- Kept Groq/OpenAI selectable and retained independent Bailian embeddings. Added selected-provider model metadata for evaluation, rather than assuming all non-Groq models use OpenAI settings. Offline evaluation remains explicitly scripted; its nominal provider label is now DeepSeek and it makes no chat requests.
- Verified transport URLs, text-only payloads, thinking control, response/model/usage normalization, omitted reasoning, native-output rejection, malformed/truncated responses, safe authentication/model/billing/quota errors, bounded retry-after handling, timeouts, redirect rejection, secret-safe settings, and optional-SDK independence with mocked HTTP.
- Full offline suite: **512 passed, 3 skipped**. Two skips are optional OpenAI SDK paths, and one is the optional shared VS Code configuration check because those files are absent in the current workspace. Tests preserve the user's editable `SHOW_TRACE=True` setting while explicitly controlling trace preference within the test. Ruff lint/format and offline lockfile checks pass. No provider-key values were printed.
- Existing Groq live reports remain historical evidence; they do not establish live DeepSeek reliability. After adding the key, the same IDE scripts use DeepSeek through the gateway. Switching only chat providers leaves the existing Bailian index compatible and does not require ingestion/rebuild.

## Retrieval simplification — local keyword search (2026-12-12)

- Removed `chromadb`, `langchain-chroma`, the embedding adapters/configuration, the persistent index/manifest code, and `ingest_policies.py`. The app no longer calls DashScope or requires embedding credentials.
- Deleted `.local/chroma` and nine isolated Chroma indexes from old evaluation runs; kept their reports and SQLite results.
- Kept RAG: policy documents remain the source of truth. Retrieval scopes them by the trusted order and dates, performs a local keyword-overlap ranking, and returns verbatim cited evidence. Policy edits apply on the next lookup.
- Updated `create_app()`, offline evaluation, the README, and the current architecture/project structure. Existing Stage 5–9 results remain in this checklist as historical evidence for the removed setup.
- Existing `.env` files may still contain `DASHSCOPE_*`, `EMBEDDING_*`, or `CHROMA_*` entries; the current settings loader ignores these extra names. They are not needed by the app and can be removed manually if desired. No key values were read or printed during this update.
- Keyword retrieval is intentionally less capable than semantic search: it can miss synonyms or paraphrases. The current setup adds no API cost and sends no policy text or query to an embedding service.
- The dependency lock was regenerated after removing the vector and embedding packages. The application and test suite were not run for this simplification.

## Recommended implementation order

```text
Stage 0: docs and environment templates
  -> Stage 1: package and IDE setup
  -> Stage 2: settings and contracts
  -> Stage 3: gateway
  -> Stage 4: business fixtures and tools
  -> Stage 5: policy documents and local keyword retrieval
  -> Stage 7: text-based ReAct loop
  -> Stage 8: confirmations and replacements
  -> Stage 9: assemble and verify with the selected chat provider
  -> Stage 10: evaluate and document
```

Application implementation and offline evaluation do not need credentials. Live model checks remain pending until the selected chat provider is configured. The current policy retrieval has no embedding endpoint. Preserve unrelated entries in the user's existing `.env` when updating templates or documentation.
