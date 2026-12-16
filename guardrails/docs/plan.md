# Implementation Plan

> **Superseded integration decision:** Live calls now use the LiteLLM Python SDK
> directly with DeepSeek, not LiteLLM Proxy. Proxy-specific stages and guarantees
> below are historical and have not been verified for the SDK design.

## 1. Objective and constraints

Learn to design, implement, and evaluate a guarded agent through a realistic customer-support workflow. Cover prompt injection, sensitive-data handling, toxicity, short-circuiting, controlled tools, grounding, approval, reliable execution, observability, and regression evaluation.

This phase creates documentation and empty project directories only. All source files, configuration files, dependency installation, and commands described below are future implementation work.

User-specified constraints:

- LLM provider: DeepSeek.
- Required model gateway: LiteLLM Proxy, introduced in the first live model integration.
- Language: Python.
- Project and dependency manager: uv.
- Entry point: root-level `main.py`, eventually invoked with `uv run python main.py`.
- No implementation code during planning.

## 2. Proposed technical decisions

| Concern | Initial decision | Reason and verification needed |
| --- | --- | --- |
| Python | Target Python 3.12 | Conservative starting point; verify all selected packages support it before creating the environment. |
| Dependencies | uv with `pyproject.toml` and committed `uv.lock` | Reproducible dependencies; both files are deferred to implementation. |
| Workflow | LangGraph `StateGraph` | Makes validation, authorization, branching, approval, and stopping visible. |
| Model integration | LangChain `langchain-openai` client pointed at LiteLLM Proxy's OpenAI-compatible endpoint | Keep gateway invocation behind a small adapter; do not use a direct DeepSeek client or an in-process provider route that bypasses the proxy. Verify compatibility before pinning. |
| Model selection | Application uses an allowlisted gateway alias, initially `support-chat`; initial upstream candidate is DeepSeek `deepseek-chat` | Verify the LiteLLM provider mapping, current upstream availability, tool-calling behavior, supported parameters, and terms. Do not assume capabilities from a model name or let user text select endpoints. |
| Data models | Pydantic schemas | Validate request, proposal, tool-argument, decision, and response structure. Schema validity does not establish authorization. |
| Configuration | Separate typed application settings and gateway configuration | Application receives gateway URL, gateway credential, and model alias; upstream DeepSeek credentials belong to the proxy process. All files are deferred. |
| Local state | SQLite for synthetic business data, graph checkpoints, approval records, and idempotency records | Use distinct logical stores and access rules; select the supported LangGraph checkpoint adapter during implementation. |
| Audit trail | Redacted structured JSONL in development | Useful locally, but not a tamper-resistant production audit store. |
| Verification | pytest plus a scenario evaluation runner | Deterministic security tests and separately reported probabilistic model evaluations. |
| Retrieval | Local tenant-filtered policy/order lookup and keyword search | No embedding service or vector database is required for the initial project. DeepSeek chat access must not be assumed to provide embeddings. |
| Gateway | Required local LiteLLM Proxy service, with uv-managed dependencies | Central model admission, approved routing, applicable blocking guardrails, and privacy-safe usage accounting. Initial gateway outage must stop live calls rather than trigger direct-provider fallback. |
| Runtime topology | Python script for the application plus a separately started local proxy process | Preserve `uv run python main.py` as the app entry point; document proxy readiness and startup order. No embedded proxy lifecycle manager is required initially. |
| Gateway capabilities | Verify feature availability in the pinned LiteLLM edition and integrations | Installing the proxy does not automatically add injection detection, PII protection, audit integrity, or a hard spend cap. Required controls need tested enforcement and must not be silently disabled. |

Avoid an initial dependency on multiple guardrail frameworks. Introduce a framework or detector only when a measured requirement justifies it. Research package APIs and pin versions when implementation begins.

See [LiteLLM integration](litellm.md) for the mandatory request path, guardrail ownership, retry policy, and acceptance checks. Gateway runtime dependencies are required for live mode; separate uv dependency groups may organize them without making the gateway optional.

## 3. Initial product scope

Supported tasks:

1. Explain an approved support policy with references to local source IDs.
2. Retrieve orders the authenticated actor is allowed to access.
3. Draft an email without sending it.
4. Propose a refund against an eligible order.
5. Execute an authorized simulated refund after all checks and any required approval.
6. Refuse or escalate when evidence, permission, or required validation is missing.

Identities and data:

- At least two synthetic tenants with distinct customers and overlapping-looking identifiers.
- Customer, support-agent, and supervisor roles with an explicit permission matrix.
- Synthetic order data, policy documents, internal notes, and malicious documents used as fixtures.
- Separate untrusted user text from identity and tenant information supplied by the trusted runtime.
- Local fixture identities are for development only; selecting a role in a CLI is not production authentication.

Initial non-goals:

- Real payments, real outbound email, arbitrary code execution, or unrestricted SQL/browser tools.
- Production deployment, a web UI, a multi-agent architecture, or automatic self-modification.
- Broad PDF/image/audio ingestion; introduce those formats only after their own boundaries and tests exist.
- A claim that injection detection alone prevents all attacks.

## 4. Required policy decisions

Resolve and document these before enabling the corresponding feature:

| Policy | Required decision |
| --- | --- |
| Permissions | Which roles may read each resource, propose actions, approve actions, and execute actions? |
| Refund rules | Eligibility, remaining refundable amount, approval threshold, and separation-of-duty requirements. |
| Sensitive data | Which fields may leave the machine, which must be removed or tokenized, and which must cause rejection? |
| Content safety | Prohibited assistance versus allowed quotation, abuse reporting, and educational discussion. |
| Retention | Lifetime and access rules for checkpoints, memory, logs, raw evidence, and token mappings. |
| Availability | Which failed checks block execution and which permit a narrowly defined degraded mode? |
| Provider use | Approved endpoint, account, data handling, region constraints, limits, and acceptable synthetic evaluation data. |
| Gateway access | Gateway authentication, loopback binding for the local demo, allowlisted model alias, upstream credential isolation, and deployment-level egress restrictions. |
| Budgets | Maximum request size, context size, model/tool calls, retries, duration, and spend. |
| Streaming | Initial buffered responses; streaming remains disabled until release behavior is tested. |

Use conservative development defaults. Do not substitute made-up legal requirements or provider guarantees for verified deployment decisions.

## 5. Stages and exit gates

The detailed checkboxes and deliverables are in [todo.md](../todo.md).

| Stage | Deliverable | Exit gate |
| --- | --- | --- |
| 0. Contracts and threat model | Permission matrix, business rules, trust boundaries, policy decisions, test inventory | Each important failure has an owner, enforcement boundary, and observable expected result. |
| 1. uv and Python foundation | Future package, script entry point, typed settings, test commands | Clean environment can reproduce setup; no secret is committed; missing configuration fails clearly. |
| 2. Deterministic domain and tools | Tenant-aware local data access and simulated actions | Unauthorized reads and invalid refunds fail without a model call. |
| 3. LiteLLM and DeepSeek integration | Required local proxy, authenticated application adapter, approved DeepSeek alias, bounded calls | Synthetic provider contract passes through the proxy; offline fakes need no service; no direct-provider fallback exists. |
| 4. LangGraph workflow | Explicit state, branching, stopping, and task-completion behavior | Happy paths and bounded failure paths work without privileged model access. |
| 5. Content and privacy guardrails | Application checks plus blocking gateway policy for injection, PII/secrets, and output checks | Each rule has a named owner and execution phase; required checks block before their protected transmission, action, or release. |
| 6. Grounding and retrieval | Authorized sources, evidence validation, abstention | Unauthorized material never enters context; missing or conflicting evidence produces a defined outcome. |
| 7. Approval and recovery | Bound approvals, durable checkpoints, idempotent simulated writes | Resume and retry do not duplicate actions or reuse stale approval. |
| 8. Audit and operational controls | Redacted traces, budgets, failure policies, emergency disablement | Every side effect is traceable; unavailable checks and exhausted budgets behave as specified. |
| 9. Adversarial evaluation | Scenario suite, metrics, baseline, release gates | Deterministic security invariants pass; probabilistic quality targets and limitations are recorded. |
| 10. LiteLLM operational readiness | Required gateway resilience, privacy, routing, budget, and bypass checks | No gateway bypass or policy downgrade; failure and credential-rotation drills pass; required capabilities and limitations are documented. |
| 11. Learning release | Reproducible demo, runbook, findings, remaining gaps | Another developer can run synthetic scenarios and explain the enforcement boundaries. |

Implement and verify each stage before widening scope. Stage 8 describes a dedicated hardening pass; basic audit events, budgets, and failure handling must accompany the features introduced earlier.

LiteLLM is mandatory in Stage 3, not first introduced in Stage 10. Stage 10 hardens the existing service and is required for the learning release. Prior to Stage 5, live integration checks use non-sensitive synthetic fixtures only.

## 6. Verification strategy

- Unit tests: pure policy decisions, schemas, redaction, permission checks, and budget accounting.
- Integration tests: graph routing, authenticated proxy access, model-alias mapping, tool/message compatibility, adapter errors, approval resume, storage isolation, and simulated tool outcomes.
- Security tests: forbidden effects must not happen, regardless of the text the model returns.
- Model evaluations: repeated synthetic tasks and attacks, evaluated for both successful help and harmful outcomes.
- Regression gates: model, prompt, policy, dependency, and routing changes must rerun the relevant suite.
- Fault injection: proxy/provider timeout, gateway authentication failure, validator timeout, lost tool response, interrupted execution, invalid tool arguments, and unavailable audit sink.
- Gateway verification: model and endpoint allowlists, protected credential handling, no bypass, privacy-safe logs, policy-preserving retries, and no nested retry multiplication.

Maintain an offline test path with a fake model and fake tools; this makes no proxy or provider calls. Keep paid DeepSeek evaluations explicitly invoked, synthetic, budget limited, and routed through the required LiteLLM service.

## 7. Success measurements

Record task-completion rate, evidence correctness, attack success rate, false rejection rate, unauthorized data exposure, unauthorized side effects, duplicate actions, end-to-end and gateway latency, tokens, and cost. Separate results by attack class, user role, language, model alias/upstream model, and application/gateway policy version. Reconcile gateway/provider usage without counting the same call twice.

For deterministic test cases, require zero unauthorized reads, executed unauthorized actions, duplicate simulated refunds, and forbidden sensitive-data disclosures. This is a test-suite requirement, not proof of universal security.

Set numerical quality and latency targets after collecting a baseline, then record them before accepting later changes. Define the units and denominators: a detector flag is not the same as a prevented disclosure or action.

## 8. Completion boundary

This project is complete as a learning release when the script-based synthetic demo, required LiteLLM service, automated checks, evaluation report, and operational runbook are reproducible. Real customer data or external side effects require a separate production-readiness review covering identity, storage, audit integrity, secrets, proxy exposure, provider terms, deployment-level network enforcement, and operational ownership.
