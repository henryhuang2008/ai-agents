# Implementation tasks: provider-neutral Deep Agents and SSE MCP

Use this checklist with the [architecture and CLI plan](deep-agents-starter-plan.md).
Stages 1–5 are complete. See the [README](../README.md), [SSE guide](stage-2b-sse.md)
and [verification report](verification.md). The starter includes an agent entry
point in `main.py`, SSE service/client, 23 evidence records, three policy tools and local audits.
No model/provider is selected by default. Production integration is excluded.

Stages 1 through 5 deliver the local starter. Production integration is outside this
project's scope. Do not mark a stage complete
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
- [x] Specify provider-neutral LLM integration and environment settings in the plan.
- [x] Create the `mcp/` service folder with its design note and specify SSE transport.

Deliverables: the three `SKILL.md` files, existing reference policies and test data,
the architecture plan, and this checklist. The documented tool contracts are implemented.

## Stage 1 — Reproducible uv project

Dependencies: stage 0.

- [x] Confirm Python 3.12 compatibility with the current Deep Agents and MCP packages.
- [x] Initialize the runner's root `pyproject.toml` and `src/business_skill_runner` layout.
- [x] Initialize `mcp/pyproject.toml` and `mcp/src/business_data_mcp` as a separate uv
      service project. Avoid an import package named `mcp` that shadows the SDK.
- [x] Add `deepagents`, `langchain`, `mcp`, `langchain-mcp-adapters` and
      `pydantic` to the runner; direct MCP client/tests justify the runner's SDK dependency.
- [x] Add `mcp` and `pydantic` to the service; keep LLM dependencies in the runner only.
- [x] Add `pytest` to both development environments and produce `uv.lock` and `mcp/uv.lock`.
- [x] Configure both src packages so entry points and tests import in their respective uv environments.
- [x] Add ignore rules for `.venv`, secrets, caches and generated `runs` outputs.
- [x] Add runner `.env.example` with `LLM_PROVIDER`, `LLM_MODEL`, optional
      `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_OPTIONS` and `MCP_SSE_URL`; no LLM settings in the service.
- [x] Document the runner's `MCP_URL` precedence over `MCP_SSE_URL` and the default SSE URL
      `http://127.0.0.1:8000/sse`.
- [x] Add `mcp/.env.example` for service bind address, port and server-only data directory.
- [x] Decide whether to read an optional `.env` file: process environment only; no automatic loader.
- [x] Verify the installed harness's skill-loading, file-access and output APIs, the
      model-constructor APIs, and SDK/adapter SSE transport support.
- [x] Perform the initial live model check: `deepseek-flash` passed at Stage 1.
      Repeat the optional diagnostic for newly adopted models; no provider is assumed.
- [x] Replace vendor-specific runtime fields with generic configuration and
      `init_chat_model`; retain the initial adapter only as an optional extra.
- [x] Move the optional diagnostic to `scripts/verify_llm.py`, outside the runtime package.
- [x] Record the tested versions and model configuration in implementation documentation.

Acceptance checks:

- [x] A fresh source copy installs from both lockfiles using `uv sync --locked` and
      `uv sync --project mcp --locked`; verified with cached downloads in offline mode.
- [x] Both packages import inside their own environments; the MCP service needs no LLM packages.
- [x] Agent configuration rejects a missing provider/model, while model-free
      configuration and tests work. Credential requirements are provider-specific.
      Wiring the guard into `main.py` remains Stage 4 work.

Deliverables: both projects' configuration, lockfiles, package skeletons and environment guidance.

Verification scope: 27 local configuration/factory/diagnostic/discovery tests, one service
environment test, discovery of all three skill metadata entries, SSE application
construction, and the original live model tool-continuation check. Full orchestration and live
SSE business-tool tests remain in later stages. MCP is constrained to `>=1.20,<2`
and locked at 1.30.0 because SDK 2.x removed the planned FastMCP import.

## Stage 2A — Evidence-only JSON records and lookup repository

Dependencies: stage 1; no model credentials required.

Status: complete. [Data contract, record guide and verification](stage-2a-data.md).

- [x] Define typed record envelopes with company, business identity, dataset/evidence
      version, normalized evidence and source references.
- [x] Implement JSON schemas and repository in `mcp/src/business_data_mcp`.
- [x] Create `mcp/data/demo/manifest.json` with dataset version and default review date.
- [x] Create `invoices.json`, `supplier_applications.json` and `purchase_requests.json`
      in `mcp/data/demo`; keep business JSON inside the service folder.
- [x] Seed multiple invoice IDs covering clean match, receipt shortfall, duplicate
      history and incomplete history. Include one number shared by two suppliers.
- [x] Expand onboarding and purchase fixture variants into distinct identified demo
      records with consistent source references; keep their original test fixtures intact.
- [x] Store no expected decision, expected finding, expected owner or expected approver
      in the server's data collections.
- [x] Index invoices by company, supplier and invoice number; index applications and
      purchase requests by company and their business ID.
- [x] Validate files at startup and reject unreadable/malformed data and duplicate keys.
- [x] Distinguish unknown/missing business facts allowed by the input contract from
      corrupt or structurally invalid stored records.
- [x] Implement explicit found, not-found and ambiguous lookup outcomes.
- [x] Restrict repository reads to the configured data root and company scope.
- [x] Support paginated invoice listing without implying complete history evidence.

Acceptance checks:

- [x] Two different IDs return their respective evidence rather than a default record.
- [x] An unknown ID returns not-found.
- [x] A shared invoice number requires supplier clarification; adding the supplier
      resolves it without crossing company boundaries.
- [x] A new valid JSON record is available after reloading the repository snapshot,
      without changing prompts or application code.
- [x] No expected test answer enters the demo repository.

Deliverables: demo collections, validated schemas, repository and lookup tests.

Verification: 41 service tests passed (40 repository tests plus the Stage 1 environment
check). Reload behavior is verified directly; server startup/restart and live SSE
round trips remain Stage 2B tasks. Original skill test fixtures were not modified.

## Stage 2B — Separate SSE MCP retrieval service

Status: complete. Real protocol calls, failures, cleanup and scoped snapshots are verified.

Dependencies: stage 2A; no model credentials required.

- [x] Implement `mcp/src/business_data_mcp/server.py` with the official SDK's FastMCP interface.
- [x] Configure HTTP+SSE transport, bound locally to `127.0.0.1:8000`, with `/sse`
      and the SDK-managed client-to-server message endpoint.
- [x] Expose host, port and data-directory launch options; resolve data paths relative
      to the service project. Keep logs separate from protocol responses.
- [x] Expose `list_invoices` and `get_invoice_review_evidence`.
- [x] Expose `get_supplier_application` and `get_purchase_request`.
- [x] Accept business identifiers, not model-supplied filesystem paths.
- [x] Return lookup status, matched identity, `evidence_ref`, dataset version,
      default review date, retrieval time and validated evidence for successful retrieval.
- [x] Return permitted candidate identifiers for ambiguity and requested identity
      for not-found; do not turn tool/process errors into missing records.
- [x] Implement runner `mcp_client.py` with `langchain-mcp-adapters`, transport `sse`,
      configured URL and a session whose lifecycle spans the run.
- [x] Check readiness using MCP initialization/tool discovery and report unreachable
      endpoints, connection timeouts and stream interruption explicitly.
- [x] Document separate service startup; closing the runner closes only its client
      session and must not stop a service used by other clients.
- [x] Register evidence references against immutable snapshots in the current
      application run/company; do not trust a reference simply because it is a string.

Acceptance checks:

- [x] A real MCP client discovers and invokes the four tools through HTTP+SSE.
- [x] Retrieval works without a model key and preserves identity and source references.
- [x] Listing, pagination, missing records and ambiguous invoices follow their contracts.
- [x] Invalid arguments, malformed stored data and unexpected server exits surface errors.
- [x] Client cleanup leaves the shared service running and other clients unaffected.
- [x] SSE stream interruption, bad URL and unavailable service produce execution errors
      rather than empty records or local JSON fallbacks.
- [x] Integration tests start their own service on an available port and clean it up.

Deliverables: MCP server entry point, client integration and transport-level tests.

## Stage 3 — Deterministic policy tools

Status: complete. Verification covered the original fixtures, boundary cases and model-free checks.

Dependencies: stage 2B; pure policy tests can begin after stage 1.

- [x] Wrap the existing invoice checker as `evaluate_supplier_invoice` (`AP-001/1.0`).
- [x] Implement `evaluate_supplier_onboarding` (`SUP-001/1.0`).
- [x] Implement `evaluate_purchase_request` (`PUR-001/1.0`).
- [x] Accept only `evidence_ref` and expected `policy_version` through registered
      policy-tool contracts; resolve data through the trusted run context.
- [x] Reject unknown, cross-run or cross-company references and policy-version mismatch.
- [x] Use decimal arithmetic and the explicit application review date, falling back
      only to the manifest date returned through MCP metadata for demo runs.
- [x] Implement test-only fixture expansion: shallowly overlay `input_overrides`
      on `base_input`; never pass `expected` to the agent or its tools.
- [x] Add per-skill result validation preserving the original business ID and source refs.
- [x] Define the result envelope for `review` versus `lookup_issue`, with run ID,
      execution time, mode, skill and policy version when applicable.
- [x] Give lookup issues a targeted evidence/clarification request, not an invented
      business finding or policy status. Define null fields explicitly for unresolved requests.
- [x] Make technical failures nonzero exits; valid holds, needs-info decisions and
      well-formed lookup issues are structured application outcomes.

Acceptance checks:

- [x] The invoice fixture and all 17 new fixture cases produce the documented results.
- [x] Tests compare status, finding-code sets, owner and approval role where applicable.
- [x] Money/date boundaries and incomplete evidence produce correct decisions.
- [x] Check that policy tools accept evidence retrieved through MCP and reject unavailable evidence.
- [x] No checker executes against a default record after lookup fails.

Deliverables: three policy tools, typed result contracts and policy tests.

## Stage 4 — Deep Agents orchestration and main.py

Status: complete. Restricted graph execution and authoritative result checks are verified.

Dependencies: stage 3, running SSE service and configured tool-capable model access.

- [x] Use built-in skill discovery with names/descriptions first and detailed
      instructions/references loaded only when needed.
- [x] Register the MCP retrieval tools and the three local policy tools with one agent.
- [x] Pass the model from the generic factory explicitly to Deep Agents; select
      the provider/model only from configuration, with no automatic fallback.
- [x] Test tool-call/result continuation and application-validated JSON output with
      the chosen model; handle unsupported provider features explicitly.
- [x] Run the agent with `REQUEST`, company context and an optional explicit skill.
- [x] Add `REVIEW_ON` and `OUTPUT` settings to `main.py`.
- [x] Resolve LLM settings, SSE URL, skill and output paths independently of the
      working directory; connect to the running server and close the client session.
- [x] Add the runner's `MCP_URL` setting and the server's `--data-dir` option. Show service startup guidance
      on connection failure and never implicitly start or stop the server from `main.py`.
- [x] Extract business IDs from requests and ask for clarification when missing or ambiguous.
- [x] Check retrieved identity against requested company, supplier and record ID.
- [x] Restrict agent file access to approved skill bodies and references; deny direct
      access to business JSON, test folders, example cases and expected answers.
- [x] Disable shell execution, unnecessary write tools and subagent delegation in
      actual harness configuration, not only instruction text.
- [x] Require a successful lookup and policy-tool result before a review response.
- [x] Validate final business fields against the checker result; explanations cannot
      change statuses, codes, owners or approval roles.
- [x] Add bounded execution/retries and explicit errors for missing tools or failed calls.
- [x] Save a local audit record with lookup identity, evidence snapshot/version,
      skill/policy hashes, tool results, model ID and Git revision when available.
- [x] Verify implemented tool names and arguments against every `SKILL.md` and the plan.

Acceptance checks:

- [x] Document the agent workflow and the editable settings for `uv run python main.py`.
- [x] One request per skill follows selection, MCP retrieval, checker and explanation.
- [x] The agent returns the checker's business result for the retrieved record and policy version.
- [x] The agent uses the configured provider and model. The standalone MCP service runs
      without LLM configuration.
- [x] Lookup issues request the missing evidence without pretending a review occurred.
- [x] A failed tool never becomes a clean recommendation or model-only fallback.

Deliverables: working agent CLI, constrained harness, evidence/result validation and audit output.

## Stage 5 — Evaluation, reproducibility and handover

Status: complete. Fresh-install tests and all 14 final live evaluations passed;
see [verification](verification.md) and [handover](../README.md).

Dependencies: stage 4 for model evaluations; run earlier-stage tests as they are built.

- [x] Run runner checks with `uv run pytest` and service checks with
      `uv --directory mcp run pytest`, using both locked environments.
- [x] Test skill selection for clear, ambiguous and unsupported requests.
- [x] Evaluate all three baseline agent requests three times and record actual
      selection, retrieval identity, checker calls and final business decisions.
- [x] Rename a nonduplicate invoice to another unused ID, update references, and
      confirm unchanged financial evidence gives the same decision.
- [x] Keep an ID fixed but change relevant quantities/prices; confirm evidence drives
      the result. Separately test an ID already recorded in supplier history.
- [x] Test unknown invoices, shared invoice numbers, foreign company context and
      adding a new record followed by server restart.
- [x] Test schema mismatch, invalid JSON, server failures, wrong SSE endpoint,
      interrupted streams, client cleanup and exhausted execution limits.
- [x] Test provider authentication errors, unsupported model IDs, rate limits and
      malformed tool arguments without fabricating a business decision.
- [x] Verify runtime file/tool restrictions and resistance to instructions embedded
      in retrieved documents; confirm expected answers cannot be accessed.
- [x] Report deterministic, MCP integration and model evaluation results separately.
- [x] Record model/version, latency, model usage, failures and known limitations.
- [x] Write setup/run instructions for both uv projects, separate SSE service startup,
      generic LLM configuration, integration-package installation and sample response shapes;
      identify demo data as snapshots and policies as illustrative.
- [x] Verify locked installation, imports, CLI execution and tests from a fresh source copy.

Acceptance checks:

- [x] Both uv sync commands and service/runner checks work from a fresh source copy; no Git commit/clone is implied.
- [x] All deterministic and MCP integration checks pass.
- [x] All baseline model runs select the correct skill, retrieve the correct record,
      use the correct checker and return matching business fields; failures are fixed
      and rerun before completion is claimed.
- [x] No application control flow hardcodes example IDs or expected decisions.
- [x] No invoice posting, supplier creation, purchase approval, payment or message send
      is exposed by this starter.

Deliverables: reproducible starter, evaluation report and user handover documentation.
