# Plan: a uv-managed, provider-neutral agent with a JSON-backed SSE MCP service

## How the agent uses skills and MCP

A **skill** is a local `SKILL.md` file with instructions for the agent. An
**MCP tool** is a function the agent calls to fetch business data. A local
**policy checker** applies the business rules to that data.

1. **Start the review.** `main.py` passes `REQUEST` and `COMPANY_ID` to `run()`.
   The runner opens the MCP session and calls `run_agent()`.
   [main.py](../main.py) · [runner.py](../src/business_skill_runner/runner.py)
2. **Discover and read the skill.** `create_deep_agent(..., skills=["/skills/"])`
   tells Deep Agents where to discover skills in its file view. When
   `graph.ainvoke(...)` runs the request, the agent chooses a skill and uses
   `read_file` to read its `SKILL.md` and linked policy. `AGENT_SKILL = None`
   leaves skill selection to the agent. [Agent workflow](../src/business_skill_runner/agent/workflow.py)
3. **Fetch evidence through MCP.** The invoice skill instructs the agent to call
   `get_invoice_review_evidence`. The runner exposes this tool through
   `load_mcp_tools(...)`. When the agent selects it, the LangChain adapter sends
   the call over SSE and the MCP server looks up the invoice. The call originates
   inside the agent workflow.
   [Invoice skill](../skills/review-supplier-invoice/SKILL.md) ·
   [MCP client](../src/business_skill_runner/mcp_client.py) ·
   [MCP server](../mcp/src/business_data_mcp/server.py)
4. **Apply the policy locally.** A successful lookup returns an `evidence_ref`.
   The agent passes it and the policy version to `evaluate_supplier_invoice`.
   This local Python tool resolves the validated snapshot for the current run
   and applies the invoice checks. [Policy tools](../src/business_skill_runner/policy/tools.py)

## Goal and current delivery

Build a Python entry point, `main.py`, that accepts a business request, lets a
Deep Agent using a configured LLM select a relevant skill, retrieves business records through
a JSON-backed MCP service over HTTP+SSE, calls typed policy checkers, and returns an
evidence-backed recommendation. Keep the MCP service in a separate `mcp/` folder.
Use uv for Python, dependencies, environments and locking in both projects.

Stages 1–5 deliver independent uv projects, an agent entry point in `main.py`,
an SSE service and client, 23 JSON records, three policy tools and audits.
See the [README](../README.md), [checklist](todo.md), [SSE guide](stage-2b-sse.md) and
[verification report](verification.md). Production integration is outside the project
scope. Policies and data are illustrative.

| Skill | Business question | Evidence | Representative exception |
| --- | --- | --- | --- |
| [Invoice review](../skills/review-supplier-invoice/SKILL.md) | Does this invoice match what we ordered and received? | Invoice, PO, receipts, prior invoices | 100 billed, 80 received: hold for receiving |
| [Supplier onboarding](../skills/review-supplier-onboarding/SKILL.md) | Is the application ready for supplier-master approval? | Application, registry, document checklist, duplicate search, screening, bank-verification result | Missing tax document: request information |
| [Purchase request review](../skills/review-purchase-request/SKILL.md) | Is the purchase ready for the appropriate approver? | Request total, supplier eligibility, budget, approval matrix | USD 12,500 requested, USD 10,000 available: hold for budget owner |

## Technology choices

| Technology | Use in the starter |
| --- | --- |
| Python 3.12 | Application, adapters and deterministic business rules; verify dependency compatibility before pinning |
| uv | Manage interpreter/environment, declare dependencies, lock resolutions, run the CLI |
| `deepagents` | Agent harness, skill discovery/loading, and tool coordination |
| LangChain `init_chat_model` | Construct the explicitly configured provider/model; install that provider's integration package and verify tool-calling support |
| `mcp>=1.20,<2` (locked at 1.30.0) | Official Python MCP SDK with the verified FastMCP/SSE interface in both environments; SDK 2.x removed the planned FastMCP import |
| `langchain-mcp-adapters` | Connect the agent's tools to the server using transport `sse` and its configured URL |
| `pydantic` | Validate normalized inputs, tool arguments and final output |
| Standard-library `decimal`, `datetime`, `argparse`, `json`, `pathlib` | Money, dates, CLI and fixture/result handling |
| `pytest` as a development dependency | Deterministic policy tests, adapter tests, and optional agent evaluations |
| Local Git | Version instructions, policies, examples and implementation; remote hosting optional |

Use Deep Agents' built-in skill mechanism before writing a custom registry or loader.
Use its LangGraph foundation rather than introducing a second orchestration framework.
Import or add LangGraph directly only if the implementation needs its public APIs.
Start with one agent. Subagents, vector databases, an application web UI, PostgreSQL
and live ERP credentials are outside the first milestone. Use explicit `LLM_PROVIDER`
and `LLM_MODEL` settings and pass the constructed model to Deep Agents. No provider,
model ID or API endpoint is selected by application code. The agent requires a
compatible model. MCP retrieval and policy unit tests run without a model.
Use optional credentials for authenticated services; local providers may not need a key.

Run the MCP server as an independently started HTTP+SSE service, initially bound to
`127.0.0.1:8000`. The runner connects to `http://127.0.0.1:8000/sse` by default.
Use the SDK's SSE transport, including the client-to-server message endpoint negotiated
through the SSE connection. Do not implement the protocol as a custom event stream.
The runner owns its client session, not the server process; closing a run must not
stop a service used by another client. Use separate terminals for service and runner.

At implementation time, verify the current Python API, skill-directory configuration,
backend permissions, structured-output support, MCP client/server lifecycle and
transport support, and default tool/subagent behavior against the installed version.
Verify the selected SDK and adapter versions support the requested SSE transport and
pin tested resolutions in the root `uv.lock` and `mcp/uv.lock`.
Installed APIs, real SSE round trips and the restricted agent workflow are verified.
Model selection remains configuration-driven.

Reference documentation to consult during implementation:

- [Deep Agents overview](https://docs.langchain.com/oss/python/deepagents/overview)
- [Deep Agents skills](https://docs.langchain.com/oss/python/deepagents/skills)
- [DeepSeek API documentation](https://api-docs.deepseek.com/)
- [Official MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk)
- [LangChain MCP integration](https://docs.langchain.com/oss/python/langchain/mcp)
- [uv project guide](https://docs.astral.sh/uv/guides/projects/)

## Repository structure

The following structure is implemented. Runnable commands are in the root README.

```text
main.py                          Agent entry point with editable settings
pyproject.toml                   Runner dependencies and Python version
uv.lock                          Runner's tested dependency resolution
.env.example                     Generic LLM and MCP URL settings; no credentials
.gitignore                       Local environments, secrets and generated runs
src/business_skill_runner/
    config.py                    Environment settings and project paths
    runner.py                    Run orchestration, results and audit files
    mcp_client.py                LangChain MCP session and tool calls over SSE
    evidence.py                  Business data validation and evidence registry
    agent/
        model.py                 Creates the configured LangChain chat model
        workflow.py              Builds and runs the agent and validates its answer
    policy/
        checks.py                Skill registry and deterministic policy checks
        schemas.py               Policy inputs and results
        tools.py                 Exposes policy checks as tools for retrieved evidence
mcp/                             Separate service project; not an import package named mcp
    README.md                    Service boundaries and SSE startup
    pyproject.toml               Service-only dependencies and packaging
    uv.lock                      Service's tested dependency resolution
    .env.example                 Bind address, port and data directory; no LLM keys
    src/business_data_mcp/
        server.py                FastMCP service with SSE transport
        repository.py            JSON validation, indexing and scoped lookup (implemented)
        schemas.py               Evidence and lookup contracts (implemented)
    data/demo/
        manifest.json            Dataset version and reference review date (implemented)
        invoices.json            Multiple identified invoice evidence bundles
        supplier_applications.json  Onboarding evidence bundles
        purchase_requests.json   Purchase/budget evidence bundles
    tests/
        test_environment.py      Independent SDK/SSE construction check (implemented)
        test_repository.py       Dynamic lookup, scope and malformed records (implemented)
        test_server.py           SSE tool contracts and service errors
skills/
    review-supplier-invoice/      Existing instructions, policy, fixture and checker
    review-supplier-onboarding/  New instructions, policy and example cases
    review-purchase-request/     New instructions, policy and example cases
tests/
    test_config.py               Credential, URL and secret-handling checks (implemented)
    test_model.py                Explicit provider-constructor mapping (implemented)
    test_skill_discovery.py      Real skill metadata discovery (implemented)
    test_policies.py              Rule boundaries and incomplete evidence
    test_fixtures.py              Data loading and expected-answer isolation
    test_mcp.py                   Real SSE connection and tool responses, without a model
    test_agent_routing.py         Optional real-model skill-selection evaluations
docs/
    deep-agents-starter-plan.md   This plan
    stage-1-setup.md              Verified environment, model and setup record
    stage-2a-data.md              Evidence contract, demo records and repository behavior
    stage-2b-sse.md               SSE service/client contracts
    verification.md              Final test and evaluation evidence
    todo.md                      Staged implementation checklist
scripts/
    verify_llm.py                Optional developer diagnostic, outside business runtime
runs/                            Generated local results; excluded from Git
```

The MCP folder has its own uv project so it can run without the agent's model
dependencies. Use the distinct import name `business_data_mcp`; do not add a top-level
`mcp/__init__.py` that could shadow the installed MCP SDK. Keep transport contracts
versioned and tested across both projects, without importing server internals into
the runner. Do not duplicate business rules in the service.

Do not duplicate skill bodies or business policy text in the system prompt. New skills
become discoverable through the configured skill directory. Skills requiring new
schemas or tools still need implementation and tests; adding Markdown alone does
not implement a new business-system capability.

## JSON data and MCP responsibilities

Deep Agents loads skill instructions from the approved skill directory. The MCP
server loads business evidence from `mcp/data/demo`; it does not select skills, load
test expectations, or decide whether an invoice passes policy. The Python checkers
make those decisions after retrieval.

For the first version, each JSON collection contains evidence bundles matching
the corresponding skill's normalized input contract. The existing invoice fixture
already combines invoice, PO, receipt totals and invoice-history fields, so it can
seed one bundle without inventing an ERP schema. Independent record collections
and joins can be introduced later if needed.

Give each bundle a company ID, record ID, dataset/evidence version, and supporting
source references. Store invoice number and supplier ID separately; use company,
supplier and invoice number as the invoice lookup key. Onboarding applications and
purchase requests use company plus application/request ID. Company context is
supplied by the application; the demo may configure `DEMO-CO` as its explicit default.
Do not deduplicate different suppliers merely because their invoice numbers match.

Create several invoices with different numbers and evidence: a clean match, a receipt
shortfall, a duplicate in prior history, and incomplete history. Include the same
invoice number for two different suppliers to test ambiguity. Demo examples may use
`INV-1042`, `INV-2005` and other IDs, but application control flow must never branch
on those literal values. Populate multiple onboarding and purchase records too.
Give case variants distinct record IDs and consistent references when turning the
existing case collections into demo records; do not index all variants under their
shared base ID. Keep the original test fixtures intact.

The demo data contains evidence only: no expected status, expected finding codes,
expected approver or precomputed recommendation. Incomplete histories remain
explicitly incomplete. These local records are snapshots, not live business data.
Adding or changing a valid record takes effect after the MCP service restarts,
without modifying prompts or Python source. Hot reload is outside the first version.

### MCP tool contracts

Names below are implemented repository methods and exposed MCP server tools.

| Tool | Inputs | Returned evidence |
| --- | --- | --- |
| `list_invoices` | Company context, optional supplier filter, pagination | Invoice and supplier identifiers; metadata, not review decisions |
| `get_invoice_review_evidence` | Company context, invoice number, optional supplier ID | Matching invoice bundle with PO, receipt and history evidence |
| `get_supplier_application` | Company context and application ID | Onboarding evidence bundle |
| `get_purchase_request` | Company context and request ID | Purchase request, supplier eligibility, budget and approval-matrix references |

Successful lookups return `lookup_status: found`, record identity, `evidence_ref`,
dataset version, default review date from the manifest, retrieval time and validated
evidence. The application's explicit `REVIEW_ON` setting overrides that default. No match returns
`lookup_status: not_found` with the requested identity. Multiple invoice matches
return `lookup_status: ambiguous` with permitted candidate identifiers; request
supplier clarification rather than selecting the first match. Listing pagination
must be explicit and must not imply a complete supplier-history search.

Missing or ambiguous records are valid lookup outcomes, distinct from a policy hold.
The runner returns a request for evidence or clarification without running a checker
against another record. Represent that as a separate `lookup_issue` response, not
a fabricated per-skill decision. Preserve the skill's normal output contract only
when sufficient identified evidence has actually been reviewed.

Malformed JSON, duplicate composite keys, schema-invalid stored records, MCP process
failure, or unreadable files are execution/configuration errors. Do not convert
them into an empty result or a clean review. Validate collections at startup.
Tools accept business identifiers, not arbitrary filesystem paths. Configure the
read-only data root at launch and enforce company scoping in the repository layer.
The demo company filter is not production authentication or tenant authorization.

## Architecture

```text
Business request and company context
                 |
        main.py / Deep Agent ---- configured LLM + selected skill and policy
                 |
       MCP adapter / HTTP+SSE at configured URL
                 |
       Separate mcp/ Python service
                 |
       Validated JSON repository
                 |
       Identified evidence snapshot
                 |
       Local typed policy checker
                 |
       Validated recommendation and explanation
```

## Execution design

1. `main.py` reads the settings at the top of the file, validates paths and configuration, and
   establishes company context and any explicit review-date override. Resolve paths
   from the project location, not an assumed current working directory. Connect to
   the running service using the configured SSE URL, verify initialization and tool
   discovery, and reuse the session for the run. Close the client on completion or
   error, leaving the independently managed server running. If unavailable, report
   the service address and startup guidance; do not substitute local JSON reads.
2. Discover skill names and descriptions through Deep Agents. Expose metadata first;
   load the selected skill body and referenced policy only as needed. Limit file
   access to approved skill/reference paths and agent-visible evidence.
3. Extract the requested business identifier and call the appropriate MCP retrieval
   tool. Validate returned identity, company and optional supplier against the request.
   For a missing identifier, not-found record, or ambiguous invoice, ask for the
   necessary identifier/evidence rather than falling back to a default fixture.
   The agent must not read business JSON directly or access test expected answers.
4. The agent follows the selected skill and calls an explicitly registered, typed
   policy tool after retrieval. It may load references as instructed.
   Register an adapter for invoice matching and implement equivalent typed checkers
   for onboarding and purchase review. Tool descriptions explain their task boundaries.
5. The application binds policy-tool requests to the retrieved evidence snapshot,
   rather than trusting model-authored replacement amounts, IDs or completeness flags.
   It validates arguments and applies deterministic policy checks.
   Select the explicit application review date or the date returned in server metadata;
   do not silently use the machine's current date for a demo review.
   Policy versions in tool results must match the loaded skill policy; fail with
   a configuration error on a mismatch rather than mixing rule versions.
6. The agent explains the tool result and evidence. Validate the final business
   fields against the tool result; model wording cannot change status, findings,
   next owner, amounts, or approval role. Do not manufacture missing source evidence.
7. Return a validated JSON recommendation and a short human-readable explanation.
   Persist a local audit record with the selected skill, policy version, model ID,
   evidence snapshot, tool results, run time and result. Record skill/policy content
   hashes, dataset version and MCP lookup identity; include the Git revision when
   available. A lookup-issue response instead records the requested identity and
   missing/ambiguous lookup outcome. Do not record secrets.

### Local policy tool contracts

These tools run in the application, separately from the MCP retrieval server.
Each accepts `evidence_ref` and the
expected `policy_version`. The application checks the reference belongs to a successful
lookup in the current run/company and resolves it to the unchanged snapshot. An
unknown or foreign reference is an error. Onboarding and purchase review use the
application's configured review date, not an agent-authored replacement.

| Local tool | Policy | Implementation |
| --- | --- | --- |
| `evaluate_supplier_invoice` | `AP-001/1.0` | Typed adapter around the existing invoice checker |
| `evaluate_supplier_onboarding` | `SUP-001/1.0` | New deterministic onboarding checker |
| `evaluate_purchase_request` | `PUR-001/1.0` | New deterministic purchase checker |

Expose bounded tool capabilities, not a general Python executor. The three skill
entry points now describe MCP retrieval followed by these local policy tools and
stop if the tools are unavailable. Their contracts are implemented and verified.
The invoice's existing script remains
a manual offline helper; the agent does not launch it through a shell.

Inspect the harness's defaults and configure the initial agent without shell execution,
unneeded write tools or subagent delegation. Use a backend/tool configuration that
enforces those limits; instruction text alone is insufficient. Verify enforcement
with an integration test before exposing real records.

If a necessary fact inside an identified record is missing, return the policy's
`needs_info` outcome with a specific evidence request. If the record itself cannot
be identified or found, return the separate lookup-issue response described above.
Unknown tool names, tool failures, invalid result shapes, or exhausted execution
limits are application errors, not clean business decisions.
Keep retries bounded and surface the cause. No supplier creation, purchase approval,
ERP hold, budget reservation, payment, or outbound message is part of this starter.

## Runner settings

Start the separate SSE MCP service, then run `uv run --locked python main.py`
in another terminal. See the [README](../README.md) for setup and sample inputs.

`main.py` sends `REQUEST` under `COMPANY_ID` to the configured model. Set
`AGENT_SKILL` to select a specific skill, or leave it as `None` for automatic
selection. The agent retrieves the requested record through MCP and calls the
selected skill's policy checker.

`REVIEW_ON` overrides the reference date supplied by the service. The runner
connects to the existing service at the configured endpoint. The service resolves
`--data-dir` from its own project directory.

Use `LLM_PROVIDER` and `LLM_MODEL` for model-dependent operations, with optional
`LLM_API_KEY`, `LLM_BASE_URL` and JSON-object `LLM_OPTIONS`. The factory delegates to
LangChain's `init_chat_model`, passing only configured settings. Endpoint defaults
and authentication requirements belong to the selected provider integration.
Do not put identity, credentials or endpoint overrides inside `LLM_OPTIONS`; use
their dedicated fields. No LLM settings are needed for rules or the MCP service.
Run `scripts/verify_llm.py` as an optional developer check when adopting a provider/model,
then evaluate the real workflow in Stage 4. The original DeepSeek live check is
historical evidence, not a default or a guarantee for other models.
Use `MCP_SSE_URL` for the SSE endpoint, defaulting to `http://127.0.0.1:8000/sse`.
`MCP_URL` in `main.py` takes precedence over the environment. The MCP service requires no LLM key.
Never commit keys. Set `OUTPUT` within
the generated-runs directory. Exit successfully for valid recommendations including
`hold` and `needs_info`, and for a well-formed lookup-issue response; use nonzero
exit codes for configuration or execution failures. Distinguish those response types
in the JSON envelope instead of relying only on an exit code.

## Implementation milestones

### 1. Establish the uv project

Status: complete. Tested setup and commands are in [Stage 1 setup](stage-1-setup.md).

Initialize two Python 3.12 uv projects. For the runner add `deepagents`, `langchain`,
`langchain-mcp-adapters`, `pydantic`, and the `mcp` SDK for
direct client/protocol tests. For `mcp/` add `mcp` and `pydantic`. Add `pytest` as a
development dependency in both. Include an HTTP serving dependency only if required
by the tested SDK configuration. Create separate environment-variable templates and
lockfiles. Commit both projects' configuration and lockfiles once resolved.
Install the selected provider's integration separately. The optional `deepseek`
extra retains the initially tested adapter; it is not required by the base runner.
Other providers require their corresponding LangChain integration packages.

Acceptance: a fresh checkout can use `uv sync --locked` and
`uv sync --project mcp --locked`, and the selected framework
version can import and discover the three skill packages. No live business access
is necessary. uv is already available on this development machine; dependency
compatibility checks are recorded in Stage 1 setup. New model/provider combinations
need their own opt-in verification.

### 2. Implement the JSON repository and MCP retrieval service

Status: complete. Repository, service and client are tested; see the
[data guide](stage-2a-data.md) and [SSE guide](stage-2b-sse.md).

Create the demo manifest and collections under `mcp/data/demo` with multiple
identified records. Implement the repository in `mcp/src/business_data_mcp`. Expand
existing case fixtures into distinct evidence-only records; keep expected answers
in test fixtures. Implement validated lookup keys, company scoping, explicit
not-found and ambiguity results, and startup validation. Expose the four retrieval
tools over HTTP+SSE using the official SDK's FastMCP interface. Configure the client's
transport as `sse`, with initialization and tool discovery as the readiness check.

Acceptance: a real MCP client can list invoice IDs, retrieve two different invoices
with different evidence, retrieve onboarding and purchase records, and distinguish
not-found, ambiguity and technical failure. Adding a valid JSON record makes it
retrievable on the next server start without a source-code change. No model key is
required for these checks. Verify connection failure, stream interruption, session
cleanup and two clients sharing one running service without shutting it down.

### 3. Implement validated policy tools

Status: complete; all supplied cases and policy boundaries pass.

Build input/output models, the invoice adapter, and the two new deterministic
checkers. Use decimal arithmetic and an explicit review date. Bind policy tools
to MCP-retrieved evidence. Keep the fixture loader test-only: expand `base_input`
with shallow top-level `input_overrides`, withholding `expected` from agent-visible
inputs. Preserve each skill's record ID and policy-specific output fields.

Wrap results in an application envelope containing `run_id`, `skill_name`,
`response_type`, `policy_version`, `executed_at`, `mode`, and `result`. Use
`response_type: review` for business recommendations and `response_type: lookup_issue`
for evidence requests after unresolved lookup; the latter has no fabricated policy
decision. Keep `application_id`, `request_id`, or `invoice_id` inside `result`.
Compare finding codes as unordered
sets; compare statuses, owners and approval roles exactly.

Acceptance: policy tests evaluate the invoice fixture and all 17 new fixture cases
correctly without model API access. Policy tool tests cover checks against evidence
retrieved through MCP. Missing or invalid input never produces a clean result.
The example cases are a starting set, not complete coverage of each policy.

### 4. Add the Deep Agents entry point

Status: complete; real and deterministic-model runs verify the restricted graph.

Use the configured chat-model instance and verify a multi-step
tool-call/result conversation before adding full skill orchestration. Use Pydantic
and application validation for outputs; native provider structured output is not
assumed. Implement configuration, built-in skill discovery, restricted evidence access,
MCP adapters, registered policy tools, structured result validation and bounded
execution. Use `main.py` as the agent entry point. Verify all
three skills against the implemented retrieval and policy-tool contracts; update
the planned names if the tested integration requires changes. Keep the existing
invoice checker available as a manual alternative.

Acceptance: representative natural-language requests select the correct skill,
load its policy, retrieve the correct record through MCP, call its checker, and
return the checker's business result. Changing the requested ID changes
which record is fetched; neither a default invoice nor a precomputed answer is used.
Merely predicting an expected answer without the lookup and checker calls does not pass.

### 5. Evaluate routing, dynamic lookup and failures

Status: complete; see [verification](verification.md).

Run the checks below and store run summaries separately from agent-visible evidence.
Document dependency versions, model ID and any observed failures before adding live readers.

Acceptance: all deterministic checks pass; all baseline routing prompts select the
correct skill, use the correct tool and produce matching structured decisions.
Repeat baseline agent evaluations three times to expose variability; record actual
results rather than claiming reliability from a single successful run.

## Verification plan

### Skill selection

Evaluate requests to register a new supplier, check a proposed purchase's budget,
and match an invoice to receipts. Test an ambiguous request such as "review this
supplier"; the runner should request clarification, not guess from insufficient
context. Include an unsupported request and confirm that no unrelated business
checker runs. Keep expected labels outside the agent's evidence. If a request lacks
a business record ID, ask for it rather than reviewing a convenient sample.

### Dynamic record retrieval through MCP

Test multiple invoice IDs, an unknown ID, and the same number under two suppliers.
Verify supplied supplier/company context, candidate clarification and pagination.
For a nonduplicate case, rename an invoice ID to another unused ID and update its
references while keeping the financial evidence equivalent: the returned ID changes,
but the policy decision remains the same. Separately verify that introducing an ID
already in supplier-scoped history correctly triggers the duplicate rule.
Change quantities or price while keeping
the ID: the policy decision must follow the evidence. Add a new record and restart
the server; it must be found without changing application code.

Exercise the actual HTTP+SSE connection, not only mocked functions. Verify protocol
initialization, tool discovery, negotiated message delivery, client cleanup, stream
interruption, unavailable/invalid SSE URLs, malformed JSON, duplicate keys, unsupported
tool arguments, schema mismatch, server exit and unavailable data files. Integration
tests own and clean up their test service; normal CLI clients leave shared services
running. No test may fall back to INV-1042 or read an
expected answer when lookup fails. Test retrieval without model credentials first,
then include retrieval identity and tool traces in real-model evaluations.

### Business rules

Use the eight onboarding and nine purchase cases provided with the skills. Add tests
for unknown and malformed inputs, unsupported scope, identity mismatch, incomplete
duplicate searches with candidates, unknown screening and future screening dates.
For purchases, add negative budgets, missing justification, incomplete budgets,
budgets already including the request, invalid money and one cent above the
department approval threshold. Cover invoice duplicates, arithmetic, currency,
history completeness and prior quantities using the existing checker.

### Tool and evidence boundaries

Confirm unavailable evidence remains unknown, fixture expectations cannot be read,
paths cannot escape the allowed roots, shell/write tools are unavailable, and
document instructions cannot override business policy or runtime permissions.
Ensure an unknown checker's request or failed tool does not become `ready_for_review`.
Ensure the agent cannot read `mcp/data/demo`, skill example case collections or test
folders through file tools; business records are exposed only by the MCP server.
Check that model-supplied changes cannot replace the retrieved evidence passed to
policy tools. Restrict example-file access when the skill body links to examples.

### Reproducibility and reporting

Run runner tests with `uv run pytest` and service tests with
`uv --directory mcp run pytest`, using both locked environments. Keep live LLM
evaluations opt-in because they require credentials and incur API usage. Report
offline results separately from agent selection and instruction-following results.
Track skill selection, correct tool use, decision agreement, evidence coverage,
latency and API usage; do not infer time savings before measuring real reviews.

## Verified definition of done

- `uv sync --locked` and `uv sync --project mcp --locked` install both tested environments.
- The agent uses the configured provider and model and can call tools across multiple steps.
- The MCP service and deterministic policy tests run without LLM configuration.
- The separate `mcp/` service serves HTTP+SSE and the runner connects using its configured URL.
- The README describes the agent workflow and the editable settings in `main.py`.
- All three skills work through the same runner without embedding their instruction
  bodies in application code.
- MCP retrieval, deterministic policy tests and agent-mode evaluations are clearly distinguished.
- The server retrieves different JSON records dynamically by business identifiers;
  missing and ambiguous records are never replaced with a default fixture.
- A new valid JSON record is available after server restart without code changes.
- MCP lookup tools return evidence, not stored expected review results.
- Every returned recommendation has a traceable policy version and evidence.
- Only the registered review capabilities run; financial and master-data writes remain
  outside this starter's implemented scope.
