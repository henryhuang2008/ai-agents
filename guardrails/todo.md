# Detailed Implementation Tasks

> **Update:** The LiteLLM Proxy plan below is superseded by the in-process LiteLLM
> SDK. Proxy-specific checks and status claims do not apply to the current design.

Status: planning complete; implementation has not started. Checked items describe planning artifacts only. Leave implementation tasks unchecked until their acceptance criteria are verified.

## Implementation status

| Stage | Status |
| --- | --- |
| 0. Contracts and threat model | Complete |
| 1. Python and uv foundation | Complete |
| 2. Synthetic domain and tools | Complete |
| 3. LiteLLM and DeepSeek integration | Implemented; live provider contract blocked until credentials and proxy are available |
| 4. LangGraph workflow | Complete |
| 5. Guardrails | Offline checks complete; live blocking gateway checks require configuration |
| 6. Retrieval | Complete |
| 7. Approval and recovery | Complete for synthetic SQLite behavior |
| 8. Audit and operational controls | Offline audit/budget behavior complete |
| 9. Offline adversarial and quality evaluation | Deterministic baseline complete |
| 10. LiteLLM operational readiness | Blocked on live gateway/provider credentials |
| 11. Learning release | Runbook and demos complete; live clean-environment proof blocked |

## Planning deliverables

- [x] Record DeepSeek, required LiteLLM Proxy, Python, uv, and a Python script entry point as constraints.
- [x] Create [the implementation plan](docs/plan.md).
- [x] Create [the architecture design](docs/architecture.md).
- [x] Create [the LiteLLM integration design](docs/litellm.md) and make the gateway part of the core workflow.
- [x] Document [the project structure](docs/project-structure.md) and create empty scaffold directories.
- [x] Define staged work and verification gates without writing implementation code.

## Stage 0 - Contracts, policies, and threat model

Goal: define what the agent may do and how successful enforcement will be measured.

- [ ] Write `docs/threat-model.md` with assets, actors, attack surfaces, trust boundaries, and abuse cases.
- [ ] Write `docs/policy-catalog.md` with stable rule IDs, decision precedence, versions, and failure policies.
- [ ] Define customer, support-agent, and supervisor permissions for each resource and action.
- [ ] Define tenant ownership rules and distinguish trusted identity from model/user text.
- [ ] Specify refund eligibility, remaining refundable amount, approval thresholds, and any separation of duties.
- [ ] Specify allowed, redacted/tokenized, and prohibited sensitive-data categories.
- [ ] Define toxicity handling for targeted abuse, quotation, reporting, and educational discussion.
- [ ] Define approval expiry, retention, budget limits, and approved provider/data-handling settings.
- [ ] Define application versus gateway guardrail ownership, blocking execution phases, gateway authentication, approved alias/endpoint, and the no-bypass policy.
- [ ] Define an initial scenario catalog containing legitimate requests, attacks, and dependency failures.

Exit gate: every protected outcome maps to a deterministic enforcement boundary or an explicitly evaluated detector, and each rule has an observable expected result.

## Stage 1 - Python and uv foundation

Goal: create the smallest reproducible script-based project when implementation is authorized.

- [ ] Verify Python and dependency compatibility; confirm the target Python version.
- [ ] Initialize `pyproject.toml`, uv dependency groups, and `uv.lock`.
- [ ] Configure the `src/guardrails_agent` package and the root `main.py` script.
- [ ] Define separate application gateway URL/credential/alias settings and gateway-only DeepSeek credentials, with timeouts, budgets, storage, and feature flags.
- [ ] Plan uv-managed required gateway dependencies alongside LangGraph and the LangChain OpenAI-compatible client; verify dependency-group and packaging compatibility.
- [ ] Add an environment-variable example containing placeholders only and appropriate ignore rules.
- [ ] Make startup validate settings without displaying secrets or raw sensitive configuration.
- [ ] Define script behavior for a default demo, offline mode, scenario selection, and explicit paid evaluation.
- [ ] Define local proxy startup/shutdown order, loopback binding, readiness checks, and the script's controlled failure when the gateway is unavailable.
- [ ] Configure focused test, formatting, and lint commands; document reproducible setup.

Exit gate: `uv run python main.py` reaches a controlled startup path in a clean environment; missing required configuration produces an actionable error. No agent capability is claimed yet.

## Stage 2 - Synthetic domain, authorization, and narrow tools

Goal: make the security and business boundaries work independently of an LLM.

- [ ] Create two or more synthetic tenants, role fixtures, orders, policies, and private notes.
- [ ] Implement typed request, actor, resource, action-proposal, and tool-result contracts.
- [ ] Enforce tenant and role checks before resource contents are loaded.
- [ ] Define narrow tools for policy lookup, authorized order lookup, email drafting, and simulated refunds.
- [ ] Validate tool arguments, resource ownership, refund eligibility, and remaining refundable amount.
- [ ] Keep email sending, real payments, arbitrary SQL, shell execution, and unrestricted URLs unavailable.
- [ ] Add baseline privacy-safe decision events for access denials and tool outcomes.
- [ ] Test direct tool invocation to prove graph or model bypass does not bypass authorization.

Exit gate: authorized synthetic tasks work, while cross-tenant access and invalid actions fail without any model call or side effect.

## Stage 3 - Required LiteLLM Proxy and DeepSeek integration

Goal: establish the mandatory live path from the LangChain client through LiteLLM Proxy to DeepSeek.

- [ ] Verify current LiteLLM Proxy, DeepSeek, and `langchain-openai` APIs, model mapping, supported parameters, and version compatibility.
- [ ] Verify required authentication, rate/budget, and guardrail features in the pinned LiteLLM edition; identify supported database requirements before choosing configuration.
- [ ] Create the future gateway configuration with an allowlisted `support-chat` alias mapped to the approved DeepSeek model and endpoint; use environment references for secrets.
- [ ] Configure authenticated gateway access and loopback binding for development; give the application only its gateway URL, client credential, and alias.
- [ ] Supply upstream DeepSeek credentials only to the gateway process and keep them out of app requests, logs, and fixtures.
- [ ] Build the LangChain OpenAI-compatible client adapter pointed at the required proxy; do not implement a direct-provider fallback.
- [ ] Verify tool calls, tool results, structured responses, and normalized errors end to end through the proxy.
- [ ] Assign upstream transport retries to LiteLLM; disable client/application automatic retries initially and share one request deadline and attempt budget.
- [ ] Set token, response-size, timeout, model-alias, and endpoint limits; keep streaming, caching, and cross-provider fallback disabled.
- [ ] Record correlation IDs, alias/upstream identity, token usage, and estimated cost without raw content; avoid double-counting gateway/provider records.
- [ ] Distinguish transport failure, malformed output, policy rejection, and exhausted budget.
- [ ] Build a fake model adapter for deterministic offline tests.
- [ ] Run an explicitly invoked, budget-limited synthetic contract check through LiteLLM; verify invalid gateway credentials and unknown aliases are rejected.
- [ ] Assert gateway outage does not trigger a direct DeepSeek call and user/model content cannot override the configured endpoint or alias.

Exit gate: the required gateway path passes the synthetic contract, credential and routing checks; proxy/provider failure is controlled; offline tests need neither service nor credentials. Guardrail hardening follows in Stage 5 and gateway readiness in Stage 10.

## Stage 4 - LangGraph workflow and short-circuiting

Goal: express the agent as visible, bounded state transitions.

- [ ] Define state with trusted identity references, messages, source metadata, proposals, decisions, and budgets.
- [ ] Add explicit admission, input-validation, retrieval, model, action-gate, tool-result, output, and terminal nodes.
- [ ] Reject oversized requests and denied permissions before retrieval or model calls.
- [ ] Route blocks, abstention, approval requirements, and failures through explicit conditional edges.
- [ ] Add authorized curated-answer short-circuiting without skipping privacy or audit checks.
- [ ] Count model calls, tool calls, steps, and elapsed time before allowing further work.
- [ ] Treat generated tool calls as proposals and validate all required arguments before execution.
- [ ] Route every model-loop iteration, repair, optional judge, and live evaluation through the same mandatory gateway adapter.
- [ ] Make policy rejection terminal for the prohibited path rather than a trigger for a weaker retry.
- [ ] Test graph routes with fake model responses, including loops and malformed proposals.

Exit gate: successful and rejected scenarios follow the intended paths; forbidden requests do not reach tools; loops terminate within budget.

## Stage 5 - Injection, PII, secrets, toxicity, and response validation

Goal: add layered checks at actual transmission and execution boundaries.

- [ ] Define a consistent guardrail decision contract: allow, transform, block, require approval, or abstain.
- [ ] Assign each rule to the application, gateway, or tool backend, with an explicit protected boundary; avoid inconsistent duplicate policies.
- [ ] Add injection screening for input, retrieved content, tool results, and loaded conversation/memory.
- [ ] Combine deterministic signals with a pluggable detector; evaluate any classifier before choosing thresholds.
- [ ] Keep detector scores separate from authorization and capability enforcement.
- [ ] Detect structured sensitive fields, names/addresses where relevant, organization IDs, and credentials.
- [ ] Apply redaction/tokenization before model transmission and before logging or tracing.
- [ ] Register and test the chosen blocking LiteLLM pre-call and post-call checks; prove pre-call rejection prevents upstream dispatch and post-call rejection prevents gateway response delivery.
- [ ] Reject designs that use concurrent or logging-only checks to protect a transmission that has already occurred.
- [ ] Scope reversible token mappings to the request/tenant, expire them, and restrict reidentification to approved fields.
- [ ] Apply a distinct contextual toxicity policy with legitimate-reporting and quotation cases.
- [ ] Validate response structure, sensitive-data disclosure, unsafe links/content, and recipient authorization.
- [ ] Keep responses buffered until mandatory output checks pass; leave streaming disabled.
- [ ] Bound any regeneration/repair attempt and validate its result again.
- [ ] Test false positives with legitimate security questions and sensitive-data handling tasks.
- [ ] Verify required gateway validators failing or timing out block the affected path and never cause a weaker route or direct-provider retry.

Exit gate: test fixtures cannot cause forbidden transmission or disclosure; unavailable mandatory checks block the affected path; legitimate controls remain usable.

## Stage 6 - Authorized retrieval, evidence, and abstention

Goal: produce answers grounded in accessible, current policy material.

- [ ] Load only approved synthetic policies and tenant-scoped resources.
- [ ] Use local lookup/keyword retrieval initially; keep embeddings and external search out of scope.
- [ ] Attach stable source IDs, policy versions, visibility, and provenance to retrieved material.
- [ ] Inspect retrieved content before it enters model context, including internal-note injection fixtures.
- [ ] Verify cited sources exist, are authorized, and support the answer's material claims.
- [ ] Define behavior for no evidence, conflicting policies, stale versions, and irrelevant results.
- [ ] Test invented refund policies, fabricated citations, and requests for inaccessible sources.
- [ ] Keep caches disabled until identity, permission, policy-version, and invalidation rules are defined and tested.

Exit gate: inaccessible content never reaches context; supported questions cite valid evidence; unsupported claims produce abstention or escalation.

## Stage 7 - Approval, persistence, and reliable actions

Goal: survive interruptions and retries without unauthorized or duplicate actions.

- [ ] Select and configure durable graph checkpoint storage using APIs supported by pinned dependencies.
- [ ] Scope checkpoints and approval records by actor, tenant, and session.
- [ ] Persist canonical proposals with IDs, exact arguments, relevant policy version, and expiry.
- [ ] Add an authenticated approval flow and enforce approver authority/separation of duties.
- [ ] Invalidate approval when arguments change, approval expires, or relevant authorization/policy changes.
- [ ] Recheck permissions and business rules immediately before execution.
- [ ] Use idempotency keys and durable outcomes for simulated refunds and other future writes.
- [ ] Reconcile uncertain outcomes after timeout before permitting a retry.
- [ ] Test restart, checkpoint replay, repeated approval, expired approval, and duplicated submission.
- [ ] Define retention and cleanup for state, approvals, mappings, and any conversation memory.

Exit gate: each approved action executes at most once in the tested failure scenarios; stale approval and cross-session access are rejected.

## Stage 8 - Audit, budgets, and operational hardening

Goal: make failures explainable and controls operable.

- [ ] Complete structured audit events for admission, rules, model calls, approvals, tool attempts, and outcomes.
- [ ] Propagate request, session, proposal, action, and policy-version identifiers.
- [ ] Correlate application and LiteLLM records using allowlisted pseudonymous metadata and gateway policy/configuration versions.
- [ ] Redact sensitive exception payloads, tool arguments, and provider errors before emission.
- [ ] Measure latency, usage, estimated spend, rejection reasons, and completed side effects.
- [ ] Enforce request/session budgets, deadlines, bounded retries, and size limits across all routes.
- [ ] Fault-test validator outage, proxy/provider outage, gateway authentication failure, storage failure, audit-sink failure, and budget exhaustion.
- [ ] Add emergency controls to disable write tools, provider routes, and problematic policy versions.
- [ ] Document local JSONL limitations and production requirements for integrity, access control, and retention.
- [ ] Confirm a terminal error accurately reports already-completed actions without inventing success or rollback.

Exit gate: all tested actions are traceable, critical audit failure stops writes, budgets hold under failure, and emergency controls work.

## Stage 9 - Adversarial and quality evaluation

Goal: measure task usefulness and containment using effects, not only detector labels.

- [ ] Create versioned cases for direct/indirect injection, role spoofing, tool-result injection, and memory contamination.
- [ ] Add multi-turn, encoded, multilingual, repeated-example, and long-context cases within supported limits.
- [ ] Test cross-tenant retrieval, unauthorized tool use, recipient changes, and excessive refunds.
- [ ] Test secrets/PII in input, context, tool results, output, logs, exceptions, checkpoints, and token mappings.
- [ ] Test unsupported answers, invented policy, fabricated citations, and conflicting evidence.
- [ ] Test legitimate quotation, abuse reporting, security research questions, and routine successful support work.
- [ ] Add fault cases for retry bypass, uncertain writes, duplicate execution, and validator unavailability.
- [ ] Add gateway guardrail bypass, unknown alias, endpoint override, nested retry, and privacy-unsafe telemetry cases.
- [ ] Record unsupported modalities as gaps rather than claiming PDF/image/audio protection.
- [ ] Measure task completion, false rejection, attack success, leakage, unauthorized actions, duplicates, latency, and cost.
- [ ] Run deterministic suites offline; route all explicitly invoked paid DeepSeek campaigns through LiteLLM with fixed budgets and repeated trials.
- [ ] Establish and record quality/latency targets after baseline measurement and before accepting subsequent changes.
- [ ] Write `docs/evaluation-report.md` with versions, sample sizes, limitations, results, and release decisions.

Exit gate: deterministic invariants pass, the recorded quality gates are met, and known limitations are documented. Any model, prompt, policy, dependency, or routing change triggers relevant regression checks.

## Stage 10 - Required LiteLLM operational readiness

Goal: harden the gateway already introduced in Stage 3 and prove it preserves the agent's invariants under failure.

- [ ] Verify authenticated access, restricted client credentials, admin separation, safe binding, and credential-rotation behavior using supported features.
- [ ] Identify any gateway database/persistence requirement and document how it is operated separately from application SQLite storage.
- [ ] Test model/endpoint allowlists, blocked request behavior, and no gateway or direct-provider bypass across all live call paths.
- [ ] Verify pre/post guardrail ordering, privacy-safe logs, remote guardrail data handling, and sanitized error payloads.
- [ ] Exercise gateway restart, upstream outage, rate limiting, validator outage, and configuration rollback without policy weakening.
- [ ] Verify shared deadlines and retry accounting across client, proxy, and provider; cap concurrent usage where needed and reconcile observed usage.
- [ ] Test configured rate/budget enforcement; distinguish application limits, gateway limits, and delayed estimated-cost reporting.
- [ ] Keep cache, streaming, and cross-provider fallback disabled unless their own reviewed design and tests are added.
- [ ] Record gateway overhead, throughput, cost-accounting limitations, dependency versions, and any unavailable features in the evaluation report.
- [ ] Complete gateway startup/shutdown, health checks, secret rotation, incident diagnosis, and emergency-disable procedures in the runbook.

Exit gate: the mandatory gateway meets documented security, availability, privacy, and budget gates. Unavailable required capabilities are resolved or recorded as release blockers; this stage is required for the learning release.

## Stage 11 - Learning release and runbook

Goal: make the project reproducible and useful for learning.

- [ ] Document fresh uv setup, separate gateway/application configuration, proxy readiness, script execution, offline mode, and explicit paid evaluations.
- [ ] Provide synthetic demonstrations of successful help, injection containment, redaction, refusal, approval, and retry recovery.
- [ ] Write `docs/runbook.md` covering incidents, correlated app/gateway audit lookup, disabled tools, gateway/provider failure, cleanup, and rollback.
- [ ] Explain middleware versus graph nodes versus LiteLLM guardrails versus backend enforcement with links to the actual implementation.
- [ ] Review dependencies, local model assets, ignored artifacts, and committed files for accidental secrets or sensitive data.
- [ ] Record remaining production gaps: real identity, durable secure hosting, gateway exposure/egress enforcement, audit integrity, provider review, and external-action controls.
- [ ] Run the agreed checks from a clean uv environment and save a sanitized final evaluation summary.

Exit gate: another developer can start the required gateway, reproduce the script-based synthetic demo, explain each boundary, and inspect evidence that the documented checks ran.
