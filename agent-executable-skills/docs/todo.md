# Implementation tasks: Deep Agents and JSON-backed MCP

Use this checklist with the [architecture and CLI plan](deep-agents-starter-plan.md).
Checked items describe completed documentation/data preparation only. Every runtime
stage is pending: `main.py`, the MCP server, uv configuration and two new checkers
have not been implemented. The existing invoice checker is a standalone helper.

Stages 1 through 5 deliver the local starter. Stage 6 is an optional later integration
phase, not a dependency for demonstrating the project. Do not mark a stage complete
until its acceptance checks have observable evidence.

## Stage 0 — Skill instructions and design

- [x] Define three review skills and illustrative business policies.
- [x] Supply the invoice fixture, eight onboarding cases and nine purchase cases.
- [x] Update the three skill entry points to retrieve records through MCP.
- [x] Define local policy-tool names and evidence-reference inputs consistently.
- [x] Remove expected answers and instructions to read test cases from runtime skill bodies.
- [x] Remove shell execution as the invoice agent's primary workflow.
- [x] Document missing identifiers, not-found records, ambiguity and unavailable tools.
- [x] Create the staged implementation checklist and link it to the architecture plan.

Deliverables: the three `SKILL.md` files, existing reference policies and test data,
the architecture plan, and this checklist. Tool contracts remain proposed until built.

## Stage 1 — Reproducible uv project

Dependencies: stage 0.

- [ ] Confirm Python 3.12 compatibility with the current Deep Agents and MCP packages.
- [ ] Initialize `pyproject.toml` and the `src/business_skill_runner` package layout.
- [ ] Add `deepagents`, `langchain-openai`, `mcp`, `langchain-mcp-adapters` and `pydantic`.
- [ ] Add `pytest` as a development dependency and produce `uv.lock`.
- [ ] Configure the src package so entry points and tests import it under `uv run`.
- [ ] Add ignore rules for `.venv`, secrets, caches and generated `runs` outputs.
- [ ] Add `.env.example` documenting `OPENAI_API_KEY` and `MODEL_NAME`, without secrets.
- [ ] Decide whether to read an optional `.env` file; if supported, document the loader.
- [ ] Verify the installed harness's skill-loading, file-access, MCP and output APIs.
- [ ] Record the tested versions and model configuration in implementation documentation.

Acceptance checks:

- [ ] A clean checkout installs using `uv sync --locked`.
- [ ] The package and required dependencies import inside the uv environment.
- [ ] Missing model credentials have a clear error in agent mode but do not prevent
      data, MCP or deterministic tests.

Deliverables: project configuration, lockfile, package skeleton and environment guidance.

## Stage 2A — Evidence-only JSON records and lookup repository

Dependencies: stage 1; no model credentials required.

- [ ] Define typed record envelopes with company, business identity, dataset/evidence
      version, normalized evidence and source references.
- [ ] Create `data/demo/manifest.json` with dataset version and default review date.
- [ ] Create `invoices.json`, `supplier_applications.json` and `purchase_requests.json`.
- [ ] Seed multiple invoice IDs covering clean match, receipt shortfall, duplicate
      history and incomplete history. Include one number shared by two suppliers.
- [ ] Expand onboarding and purchase fixture variants into distinct identified demo
      records with consistent source references; keep their original test fixtures intact.
- [ ] Store no expected decision, expected finding, expected owner or expected approver
      in the server's data collections.
- [ ] Index invoices by company, supplier and invoice number; index applications and
      purchase requests by company and their business ID.
- [ ] Validate files at startup and reject unreadable/malformed data and duplicate keys.
- [ ] Distinguish unknown/missing business facts allowed by the input contract from
      corrupt or structurally invalid stored records.
- [ ] Implement explicit found, not-found and ambiguous lookup outcomes.
- [ ] Restrict repository reads to the configured data root and company scope.
- [ ] Support paginated invoice listing without implying complete history evidence.

Acceptance checks:

- [ ] Two different IDs return their respective evidence rather than a default record.
- [ ] An unknown ID returns not-found.
- [ ] A shared invoice number requires supplier clarification; adding the supplier
      resolves it without crossing company boundaries.
- [ ] A new valid JSON record is available after restarting the repository/server,
      without changing prompts or application code.
- [ ] No expected test answer enters the demo repository.

Deliverables: demo collections, validated schemas, repository and lookup tests.

## Stage 2B — Local MCP retrieval server

Dependencies: stage 2A; no model credentials required.

- [ ] Implement `mcp_server.py` using the official `mcp` SDK's FastMCP interface.
- [ ] Use local `stdio` transport; send diagnostic logs to stderr only.
- [ ] Expose `list_invoices` and `get_invoice_review_evidence`.
- [ ] Expose `get_supplier_application` and `get_purchase_request`.
- [ ] Accept business identifiers, not model-supplied filesystem paths.
- [ ] Return lookup status, matched identity, `evidence_ref`, dataset version,
      retrieval time and validated evidence for successful retrieval.
- [ ] Return permitted candidate identifiers for ambiguity and requested identity
      for not-found; do not turn tool/process errors into missing records.
- [ ] Implement `mcp_client.py` using `langchain-mcp-adapters` and a connection whose
      lifecycle spans the run, with subprocess cleanup after success or failure.
- [ ] Register evidence references against immutable snapshots in the current
      application run/company; do not trust a reference simply because it is a string.

Acceptance checks:

- [ ] A real MCP client discovers the four retrieval tools and invokes them over stdio.
- [ ] Retrieval works without a model key and preserves identity and source references.
- [ ] Listing, pagination, missing records and ambiguous invoices follow their contracts.
- [ ] Invalid arguments, malformed stored data and unexpected server exits surface errors.
- [ ] Startup/shutdown leaves no orphan server process and no diagnostic text corrupts
      the MCP protocol stream.

Deliverables: MCP server entry point, client integration and transport-level tests.

## Stage 3 — Deterministic policy tools and rule mode

Dependencies: stage 2B; pure policy tests can begin after stage 1.

- [ ] Wrap the existing invoice checker as `evaluate_supplier_invoice` (`AP-001/1.0`).
- [ ] Implement `evaluate_supplier_onboarding` (`SUP-001/1.0`).
- [ ] Implement `evaluate_purchase_request` (`PUR-001/1.0`).
- [ ] Accept only `evidence_ref` and expected `policy_version` through registered
      policy-tool contracts; resolve data through the trusted run context.
- [ ] Reject unknown, cross-run or cross-company references and policy-version mismatch.
- [ ] Use decimal arithmetic and the application's explicit review date.
- [ ] Implement test-only fixture expansion: shallowly overlay `input_overrides`
      on `base_input`; never pass `expected` to the agent or its tools.
- [ ] Add per-skill result validation preserving the original business ID and source refs.
- [ ] Define the result envelope for `review` versus `lookup_issue`, with run ID,
      execution time, mode, skill and policy version when applicable.
- [ ] Give lookup issues a targeted evidence/clarification request, not an invented
      business finding or policy status. Define null fields explicitly for unresolved requests.
- [ ] Add `main.py` rule mode with explicit skill/record/company inputs and optional
      supplier context for invoices; retrieve through MCP before checking.
- [ ] Make technical failures nonzero exits; valid holds, needs-info decisions and
      well-formed lookup issues are structured application outcomes.

Acceptance checks:

- [ ] The invoice fixture and all 17 new fixture cases produce the documented results.
- [ ] Tests compare status, finding-code sets, owner and approval role where applicable.
- [ ] Money/date boundaries and incomplete evidence produce correct decisions.
- [ ] Model-free rule mode demonstrates MCP retrieval followed by its checker.
- [ ] No checker executes against a default record after lookup fails.

Deliverables: three policy tools, typed result contracts, rule CLI and policy tests.

## Stage 4 — Deep Agents orchestration and main.py

Dependencies: stage 3 and configured model access.

- [ ] Use built-in skill discovery with names/descriptions first and detailed
      instructions/references loaded only when needed.
- [ ] Register the MCP retrieval tools and the three local policy tools with one agent.
- [ ] Implement `--mode agent`, `--request`, company context and optional explicit skill.
- [ ] Retain rule mode and add `--review-on` and output configuration from the plan.
- [ ] Resolve model, data, skill and output paths/configuration independently of the
      working directory; automatically launch and close the MCP connection.
- [ ] Extract business IDs from requests and ask for clarification when missing or ambiguous.
- [ ] Check retrieved identity against requested company, supplier and record ID.
- [ ] Restrict agent file access to approved skill bodies and references; deny direct
      access to business JSON, test folders, example cases and expected answers.
- [ ] Disable shell execution, unnecessary write tools and subagent delegation in
      actual harness configuration, not only instruction text.
- [ ] Require a successful lookup and policy-tool result before a review response.
- [ ] Validate final business fields against the checker result; explanations cannot
      change statuses, codes, owners or approval roles.
- [ ] Add bounded execution/retries and explicit errors for missing tools or failed calls.
- [ ] Save a local audit record with lookup identity, evidence snapshot/version,
      skill/policy hashes, tool results, model ID and Git revision when available.
- [ ] Verify implemented tool names and arguments against every `SKILL.md` and the plan.

Acceptance checks:

- [ ] `uv run python main.py --help` documents both modes and current configuration.
- [ ] One request per skill follows selection, MCP retrieval, checker and explanation.
- [ ] Agent mode and rule mode agree on the same record and policy version.
- [ ] Lookup issues request the missing evidence without pretending a review occurred.
- [ ] A failed tool never becomes a clean recommendation or model-only fallback.

Deliverables: working agent CLI, constrained harness, evidence/result validation and audit output.

## Stage 5 — Evaluation, reproducibility and handover

Dependencies: stage 4 for model evaluations; run earlier-stage tests as they are built.

- [ ] Run deterministic checks using `uv run pytest` with the locked environment.
- [ ] Test skill selection for clear, ambiguous and unsupported requests.
- [ ] Evaluate all three baseline agent requests three times and record actual
      selection, retrieval identity, checker calls and final business decisions.
- [ ] Rename a nonduplicate invoice to another unused ID, update references, and
      confirm unchanged financial evidence gives the same decision.
- [ ] Keep an ID fixed but change relevant quantities/prices; confirm evidence drives
      the result. Separately test an ID already recorded in supplier history.
- [ ] Test unknown invoices, shared invoice numbers, foreign company context and
      adding a new record followed by server restart.
- [ ] Test schema mismatch, invalid JSON, server failures and exhausted execution limits.
- [ ] Verify runtime file/tool restrictions and resistance to instructions embedded
      in retrieved documents; confirm expected answers cannot be accessed.
- [ ] Report deterministic, MCP integration and model evaluation results separately.
- [ ] Record model/version, latency, model usage, failures and known limitations.
- [ ] Write setup/run instructions with runnable example questions and expected response
      shapes; identify demo data as snapshots and policies as illustrative.
- [ ] Verify setup and all documented commands from a fresh checkout.

Acceptance checks:

- [ ] `uv sync --locked` and documented CLI commands work from a fresh checkout.
- [ ] All deterministic and MCP integration checks pass.
- [ ] All baseline model runs select the correct skill, retrieve the correct record,
      use the correct checker and return matching business fields; failures are fixed
      and rerun before completion is claimed.
- [ ] No application control flow hardcodes example IDs or expected decisions.
- [ ] No invoice posting, supplier creation, purchase approval, payment or message send
      is exposed by this starter.

Deliverables: reproducible starter, evaluation report and user handover documentation.

## Stage 6 — Optional production integration

Dependencies: successful local pilot and organization-approved requirements.

- [ ] Replace the MCP server's JSON repository with authorized read-only business APIs
      or database readers while retaining validated tool contracts.
- [ ] Add real authentication, tenant authorization and least-privilege data access.
- [ ] Replace illustrative policies with approved versions and review the implemented rules.
- [ ] Evaluate historical reviewed cases and resolve extraction, completeness and identity issues.
- [ ] Add checkpoints/persistence when workflows must pause for people and resume.
- [ ] Measure reviewer corrections, exception misses, review time and operating costs.
- [ ] Specify any future write workflow separately, including authority, idempotency,
      concurrency, fresh evidence checks and retry handling.

Acceptance: business owners approve observed behavior and the integration's operating
requirements are met. This stage does not authorize live writes by itself.
