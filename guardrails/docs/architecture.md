# Planned Architecture

> **Superseded integration decision:** The current live path uses the in-process
> LiteLLM Python SDK, not a proxy. Gateway-specific controls below are not provided
> by this deployment and must not be assumed to exist.

Status: design only. All components and flows below are future implementation work.

## 1. Responsibilities and trust boundaries

| Boundary | Trusted authority | Untrusted material | Enforcement |
| --- | --- | --- | --- |
| Request admission | Runtime identity and configured policy | User text and uploaded content | Authentication adapter, role/tenant authorization, size and budget limits. |
| Retrieval | Authorized repository and resource metadata | Document bodies, notes, search results | Filter permissions before loading content; carry source IDs and provenance. |
| Model call | Application instructions and adapter configuration | User content, retrieved content, tool results | Content screening, minimization, explicit source separation, approved provider route. |
| Gateway admission and routing | LiteLLM policy and configured upstream credentials | Application requests, model aliases, metadata | Authenticate gateway callers, allowlist alias/endpoint, enforce applicable blocking checks, bound retries, and redact telemetry. |
| Action execution | Tool service and domain policy | Model-proposed tool names and arguments | Narrow schemas, fresh authorization, business rules, approval, idempotency. |
| Response release | Output policy and authorized recipient | Generated text, citations, links, tool summaries | Disclosure/content checks, evidence verification, safe rendering. |
| Persistence | Scoped storage and retention policy | Conversation text and proposed memory writes | Tenant/session ownership, minimization, encryption where required, expiry. |

The model is not an identity provider, permission engine, refund-policy authority, or keeper of secrets. An injection detector returns a policy signal; tools and storage enforce capability boundaries.

## 2. Planned graph

```mermaid
flowchart TD
    A[Python script request] --> B[Admit request and establish trusted identity]
    B --> C[Validate input and handle sensitive data]
    C --> D[Retrieve only authorized context]
    D --> E[Inspect and minimize context]
    E --> P[Authenticated LiteLLM admission and blocking pre-call checks]
    P --> F[Approved DeepSeek call with bounded retries]
    F --> Q[Blocking gateway response checks]
    Q --> G{Answer or action proposal?}
    G -->|Answer| H[Validate evidence, disclosure, and content]
    H --> I[Release buffered response]
    G -->|Action| J[Authorize tool and validate business rules]
    J --> K{Approval required?}
    K -->|Yes| L[Persist proposal and interrupt]
    L --> M[Verify approver, proposal, and current permissions]
    K -->|No| N[Execute idempotent simulated tool]
    M --> N
    N --> O[Inspect and minimize tool result]
    O --> P
    C -->|Reject| R[Safe response and terminal decision]
    E -->|Reject| R
    J -->|Reject| R
    M -->|Reject or expired| R
    H -->|Reject| R
    P -->|Reject or unavailable| R
    Q -->|Reject or unavailable| R
```

Budget and deadline checks apply before each model call and tool execution. Every model-loop iteration goes through LiteLLM, including calls after tool results; the application has no direct-provider route. Every decision and attempted side effect produces an audit event. Proxy/provider errors, unavailable checks, and exhausted budgets route to explicit safe terminal outcomes.

An approved FAQ shortcut may return an authorized curated response before generation. It still passes admission, relevant privacy checks, response authorization, and audit recording. Caching is deferred until ownership and invalidation rules are tested.

## 3. LangGraph, LangChain, and middleware

- Use a custom LangGraph workflow for business-visible gates, conditional routing, and durable approval.
- Use a LangChain OpenAI-compatible client configured exclusively for LiteLLM Proxy, with message abstractions behind the gateway adapter. The proxy maps the approved alias to DeepSeek.
- If a LangChain `create_agent` component is later embedded, use its middleware for reusable lifecycle checks supported by the pinned version.
- A custom `StateGraph` must explicitly call validators or wrappers; it does not inherit middleware merely because LangChain is installed.
- Validate every tool execution in the tool service, even when the graph or middleware already checked it.
- Callbacks and traces observe events. They do not establish an enforcement gate by themselves.
- LiteLLM guardrails execute at a separate service boundary. They require explicit configuration and blocking-phase tests; they do not inherit application middleware and do not replace the application's tool or resource authorization.

## 4. Guardrail decision contract

Plan a structured decision carrying request ID, stage, policy/rule IDs, policy version, action, user-safe reason code, and redacted diagnostic metadata. Possible actions include allow, transform, block, require approval, and abstain.

Keep detector confidence separate from the enforcement decision. Define precedence for multiple checks. A mandatory block must survive later checks, retries, alternate models, gateway routes, and cache hits.

Use cheap deterministic checks first, then bounded specialist checks when justified. Bound any repair or regeneration attempt and rerun the required validations. Do not turn a policy rejection into automatic provider failover.

## 5. Injection and content controls

Inspect user input, retrieved material, tool results, and loaded memory at their own boundaries. Preserve provenance and avoid granting authority to instructions quoted inside those sources. Include direct, indirect, multi-turn, encoded, multilingual, and long-context attacks in evaluation.

Begin with deterministic signals and an interchangeable detector interface. Evaluate a classifier before relying on its score. If an LLM judge is introduced, minimize its input and treat its output as untrusted structured data; using the same provider is not independent corroboration.

Assess toxicity separately from injection. Allow policy-defined quotation, support reports, and educational discussion while rejecting prohibited assistance. Detect sensitive fields using suitable structured patterns and entity recognition; include organization-specific identifiers and secret formats.

## 6. Privacy lifecycle

1. Classify input before any external transmission or content logging.
2. Block prohibited secrets; redact or tokenize approved sensitive fields.
3. Keep reversible mappings local, access-controlled, request/tenant scoped, and short lived.
4. Apply minimization again to retrieved context and tool results.
5. Reidentify only explicitly approved response fields for an authorized recipient.
6. Validate the final response before release; disable streaming initially.
7. Apply retention rules to checkpoints, memory, mappings, audit metadata, and evaluation artifacts.

LiteLLM is a separate service boundary even when hosted locally; minimize content before sending it to the proxy and redact gateway telemetry before emission. DeepSeek remains an external boundary. Another remote moderation, tracing, embedding, or guardrail service would introduce an additional boundary and requires its own data-handling decision. Local detectors may require downloaded model assets; record their provenance and licenses.

## 7. Actions, approvals, and recovery

Represent tool calls as proposals with validated names and arguments. Compute financial eligibility and amounts in domain code, never from model assurance. Recheck tenant ownership and current permissions immediately before execution.

Bind approval to a stable proposal ID, actor, tenant, canonical arguments, policy version, and expiry. Authenticate the approver independently and apply separation of duties when policy requires it. Changed arguments or relevant policy changes invalidate the approval.

Use idempotency keys and durable outcomes for writes. After a timeout, reconcile whether the action occurred before retrying. Account for LangGraph checkpoint replay: irreversible effects must not be repeated when a node resumes or reruns. The simulated backend must demonstrate this behavior before any real integration is considered.

## 8. Failure behavior

| Failure | Planned behavior |
| --- | --- |
| Missing identity or failed authorization | Reject before resource access. |
| Required privacy, permission, or action validator unavailable | Block the affected transmission or action and record the failure. |
| Optional low-risk feature unavailable | Use only its documented degraded path; never silently skip mandatory checks. |
| LiteLLM unavailable or gateway authentication fails | Stop live model calls; report a safe error; never fall back to direct DeepSeek. |
| Unknown model alias or unapproved upstream endpoint | Reject before provider dispatch. |
| DeepSeek timeout/rate limit | LiteLLM owns bounded upstream transport retries; application/client automatic retries are disabled initially to prevent multiplication. All attempts share a deadline and budget. |
| Malformed model response | Reject or attempt a bounded repair; validate again before use. |
| Policy rejection | Stop the prohibited path; do not retry through a weaker policy or provider. |
| Tool timeout after possible write | Check durable action status before any retry. |
| Approval expired, changed, or denied | Do not execute; require a fresh valid proposal if appropriate. |
| Critical audit persistence unavailable | Stop write actions when mandatory audit evidence cannot be recorded. |
| Step/time/cost budget exhausted | Terminate predictably and report any already-completed action accurately. |

## 9. Audit and operational controls

Log pseudonymous actor ID, tenant, request/session/proposal IDs, stage, decision, application/gateway rule and policy version, model alias and upstream identity, tool outcome, latency, and usage. Propagate only allowlisted correlation metadata between application and gateway. Redact before emission and avoid raw prompts, gateway/upstream credentials, and sensitive exception payloads. Reconcile usage across layers rather than double-counting it.

Development JSONL is not immutable evidence. A production design needs restricted access, retention, integrity protection, monitoring, and a suitable centralized sink. A hash of predictable sensitive data is not anonymization; use keyed correlation only when required and with key-management rules.

Provide controls to disable an action tool, provider route, or policy version without editing prompts. Record configuration versions so evaluations and investigations can reproduce behavior.

## 10. Required LiteLLM boundary

The live topology is `main.py -> LangGraph/LangChain gateway adapter -> LiteLLM Proxy -> DeepSeek`. The application script remains the entry point; a separately started uv-managed local proxy is a required dependency for live mode. Offline fakes do not contact either service.

Supply the application with a gateway URL, a restricted gateway credential, and an approved alias. Supply the DeepSeek API key only to the gateway process. Do not send upstream keys in application requests or allow prompts to override routing. Local process configuration is not proof of host-level isolation; deployment network and secret controls must enforce that boundary in production.

Keep domain authorization in the application and backend. Configure blocking gateway pre-call checks for content that must not reach DeepSeek, and blocking post-call checks for output that must not leave the gateway. Concurrent or logging-only checks cannot establish those guarantees. The application still validates context, tool proposals, final evidence, recipients, and any reidentified output.

Explicitly test gateway authentication, logging, guardrail placement, retries, caches, alias/endpoint allowlists, and data-region constraints. Cache, response streaming, and cross-provider fallback remain disabled initially. Any secondary provider remains disabled until explicitly approved; choosing LiteLLM does not authorize a new provider.

Detailed ownership, configuration expectations, and acceptance criteria are in [LiteLLM integration](litellm.md). Stage 3 introduces the required gateway; Stage 10 hardens it before release.
