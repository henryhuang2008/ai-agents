# Required LiteLLM Integration

> **Superseded design:** The application now uses `litellm.completion` in-process
> with `deepseek/deepseek-chat` and `DEEPSEEK_API_KEY`. No proxy is used. The
> proxy-specific architecture, controls, and acceptance checks below are historical;
> they are not guarantees of the SDK integration.

Status: planning only. No gateway configuration, dependencies, service, credentials, or application code have been created.

## 1. Architecture decision

Use **LiteLLM Proxy as a required service** from the first live DeepSeek integration. This design chooses the proxy deployment rather than using only the in-process LiteLLM SDK. It provides a visible model admission and routing boundary for the learning project.

The required request path is:

`main.py -> LangGraph -> LangChain gateway adapter -> LiteLLM Proxy -> DeepSeek`

The root Python script remains the application entry point, eventually invoked with `uv run python main.py`. A separately started local LiteLLM process uses uv-managed dependencies and must be ready before live mode starts. The default script does not need to supervise that process. Offline tests and demonstrations use a fake adapter and contact neither proxy nor provider.

All live model calls use this path, including tool-loop continuation, regeneration/repair, any optional LLM-based judge, and paid evaluations. Direct application-to-DeepSeek calls and automatic fallback around the proxy are excluded.

## 2. Client, routing, and dependencies

- Use a LangChain OpenAI-compatible client through the planned `providers/` adapter, configured with the gateway endpoint and credential.
- Expose one approved model alias initially, `support-chat`, mapped by the proxy to the selected DeepSeek model. The initial upstream candidate is `deepseek-chat`; verify current LiteLLM naming, endpoint, parameters, and model support before implementation.
- Do not let user messages, model proposals, arbitrary request metadata, or script content choose a new provider or override the endpoint.
- Use uv to manage the application's LangGraph/LangChain packages and the required proxy dependencies. Organizing proxy dependencies into a separate uv group does not make them optional for live mode.
- Verify exact versions, feature availability, tool-call compatibility, structured-response behavior, and any required extra packages before locking dependencies.
- Verify whether selected authentication, persistent per-key limits, or spend features require a supported gateway database. Application SQLite does not imply support for the proxy's persistence requirements. Provision the supported service where needed or assign a documented application-side control; do not claim an unavailable gateway guarantee.

Do not add a direct DeepSeek LangChain integration as a second live invocation route. The gateway owns provider translation; the application owns the workflow.

## 3. Configuration and credentials

| Location | Planned settings | Restrictions |
| --- | --- | --- |
| Application environment | Gateway URL, client credential, approved alias, request deadline, per-task limits | No upstream DeepSeek key; no user-controlled base URL. |
| Gateway environment | DeepSeek credential, gateway auth/admin secrets, supported persistence connection when required | Never include literal secrets in committed configuration or audit events. |
| Future `gateway/litellm.yaml` | Alias mapping, approved endpoint, configured checks, timeouts, limits, safe environment references | No configuration file is created during planning; verify schema against pinned LiteLLM. |
| Runtime state | Required gateway persistence and usage metadata | Separate ownership, access, backup, and retention from application data. |

Use loopback binding for the local learning demo. Separate gateway administration from ordinary application access using supported authentication features. If a required restricted-credential capability is unavailable in the selected deployment, resolve it before claiming that isolation; do not silently give the application unrestricted administrative access.

For any later remote deployment, define TLS, network reachability, secret management, and gateway/upstream egress restrictions. Keeping a key in a different process on the same developer machine is configuration separation, not proof of strong host-level isolation.

## 4. Guardrail ownership

| Control | Primary owner | Role of the other layers |
| --- | --- | --- |
| Trusted user identity, tenant access, document visibility | Application/domain/backend | Gateway identity is service access, not proof of an end user's entitlement. |
| Input/context minimization and PII token mappings | Application | Gateway may apply an additional configured disclosure check but must not own unrestricted reversible mappings. |
| Model admission and approved alias/upstream endpoint | LiteLLM | Application selects only configured aliases and has no bypass route. |
| Blocking model-bound content checks | Named gateway policies plus application checks at source boundaries | Define exact inputs, execution phase, failures, and policy versions; avoid contradictory duplication. |
| Tool arguments, permissions, business rules, approval | Tool service/backend with graph gates | Gateway cannot authorize a refund based solely on a tool-call message. |
| Provider-output blocking checks | LiteLLM before response delivery | Application still checks tool proposals, evidence, recipient permissions, and final/reidentified content. |
| Graph steps, task deadline, simulated side effects | Application | Gateway enforces supported call/rate/spend limits; both use consistent accounting. |
| Audit evidence and incident correlation | Application and gateway | Use allowlisted pseudonymous IDs and redact before each system emits telemetry. |

Installing LiteLLM does not automatically supply injection detection, redaction, toxicity moderation, complete audits, or authorization. Stage 5 must configure the selected validators/integrations and verify them with effects-based tests.

## 5. Execution phases and short-circuiting

1. The application authenticates the actor, checks access, minimizes sensitive content, and can short-circuit before a model request.
2. LiteLLM authenticates the service caller, validates the alias and limits, and runs required **blocking pre-call checks** before DeepSeek dispatch.
3. A failed mandatory admission check stops the request with a safe reason code and redacted audit metadata.
4. Only an allowed request reaches the configured DeepSeek endpoint.
5. Required **blocking response checks** run before content leaves the gateway.
6. The application validates any proposed action before execution, or validates the final answer before user delivery.

Verify actual hook names, error propagation, and execution order in the pinned version. Concurrent checks that run alongside generation cannot guarantee that content was withheld from the provider. Logging-only checks cannot prevent transmission or delivery.

Keep responses buffered initially. A gateway-approved response is not permission to execute a tool. A policy block is terminal for the prohibited path, not a reason to change provider, lower thresholds, or skip a validator.

## 6. Reliability, retries, and budgets

- Let LiteLLM own bounded upstream transport retries initially; disable automatic client/application retries to avoid multiplying attempts across layers.
- Apply a shared deadline, explicit attempt ceiling, context/output limits, and request/session model-call budget.
- Never retry authorization failures, policy blocks, or invalid aliases as transient provider errors.
- Return a controlled failure when the proxy is unavailable; do not call DeepSeek directly.
- Keep cross-provider fallback disabled. A future approved fallback would need the same policies, compatible capabilities, privacy terms, and tests.
- Keep response caching disabled until tenant/permission-aware keys, retention, invalidation, guardrail ordering, and gateway cache behavior are verified.
- Preserve the application's idempotency and approval rules for tool side effects. Gateway retries are not a substitute for write reconciliation.
- Distinguish observed token usage, estimated currency cost, and enforceable reservations/limits. Do not claim a hard spend cap from delayed cost reporting alone; account for retries and concurrent work in any hard-limit design.

Record unavailable required features as blockers. Application-side limits may supply an explicitly documented enforcement boundary when suitable; leaving a control unenforced is not an acceptable fallback.

## 7. Privacy and audit

Redact before application logs and before gateway logs. Disable raw prompt/response capture in ordinary telemetry, including exceptions, debugging, and optional callbacks. Passing sensitive text through a proxy does not make it safe to log.

Correlate request IDs, application/gateway policy versions, model alias/upstream identity, decision codes, latency, and usage. Do not trust user-supplied metadata as an actor or tenant authorization claim. Reconcile the same upstream call across telemetry sources to avoid double-counted cost.

Review data transmitted to any remote guardrail or tracing integration as an additional external boundary. Keep credentials and reversible PII mappings out of those integrations.

## 8. Planned acceptance checks

- A synthetic end-to-end request follows the approved alias through LiteLLM to DeepSeek and returns validated output.
- Invalid gateway credentials, unknown aliases, and unapproved routing attempts are rejected.
- Pre-call rejection results in zero upstream dispatches for the test request.
- Post-call rejection delivers no prohibited content to the application; application checks still protect any subsequent transformation and tool execution.
- Missing or timed-out mandatory validators stop their protected path.
- Proxy outage, rate limits, upstream timeout, restart, and credential rotation do not create a weaker route or unbounded retries.
- All live call sites use the gateway adapter; adapter tests capture attempted requests, and deployment-level egress controls are tested before production.
- Gateway/client logs and error paths do not contain fixture secrets or forbidden sensitive fields.
- Offline checks run without a proxy, upstream key, or paid network call.
- The runbook documents proxy startup, readiness, shutdown, authentication, persistence where required, rollback, and incident lookup.

Stage 3 establishes this mandatory integration. Stage 5 implements and verifies layered guardrails. Stage 10 proves operational readiness. Stage 11 requires these gates for the learning release.
