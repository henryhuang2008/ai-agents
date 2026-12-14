# Hierarchical Multi-Agent Supervisor Plan

Updated: 2026-12-12.

Status: draft for review. The previous implementation was deleted. The current project contains documentation only; no application, environment, dependencies, or tests are implemented.

## 1. Working agreement

This revision is planning work only. Do not create source code, scaffold a package, install dependencies, generate a lockfile, or make model requests until the user explicitly authorizes implementation. Approving an architectural detail does not by itself authorize implementation.

Use this file for scope and decisions, [TODO.md](TODO.md) for task status, and [architecture.md](architecture.md) for component boundaries. All implementation tasks start unchecked after the reset.

## 2. Requirements and proposed scope

| Item | Decision |
| --- | --- |
| Application | Hierarchical multi-agent supervisor |
| Language and environment | Python 3.12, managed exclusively with uv |
| Startup | Plain root-level `main.py` script |
| Agent framework | LangChain agents, with specialists exposed as supervisor-callable tools |
| LLM integration | LangChain DeepSeek: `langchain-deepseek`, using `ChatDeepSeek` |
| Workflow | LangGraph for state, checkpoints, interruption, and resumption |
| Human-in-the-Loop | Included in the proposed MVP for policy-required approvals and escalation |
| Initial persistence | Local SQLite checkpoints and a separate action ledger |
| Initial interface | Python functions called from the script; no CLI framework |

The retail missing-delivery example remains the proposed reference domain from our earlier discussion. It is an example used to validate the architecture; the core workflow should not depend on retailer-specific implementation details.

Proposed reference request: a customer reports a delivered-but-missing order and asks for a resolution before a specified deadline.

The desired outcome is an evidence-backed recommendation, followed by a policy-compliant simulated remedy when authorized, or an explicit request for information or human review.

## 3. MVP boundaries

Include one main supervisor and support, logistics, and payments specialists. Use synthetic order, carrier, inventory, and payment records. Implement bounded delegation, validated findings, deterministic policy, Human-in-the-Loop, restart recovery, and simulated refund or replacement execution.

The supervisor-to-specialist relationship provides the first hierarchy. A logistics supervisor with its own worker agents is an optional later extension, after measuring the simpler design.

Defer real retailer integrations, production deployment, a web application, an API server, retrieval/embeddings, autonomous agent creation, and model routing by role. These are not prerequisites for the reference workflow.

## 4. LangChain DeepSeek integration

All agents will obtain their model from one shared factory built around `ChatDeepSeek` from `langchain-deepseek`. Application code will use this LangChain integration for model requests. Do not replace it with application-level direct OpenAI SDK calls or an automatic alternative provider wrapper.

The user's specific integration choice takes precedence over the parent project instructions' generic direct-SDK recommendation. A transitive SDK dependency used internally by LangChain does not change the chosen application interface.

The factory will load `DEEPSEEK_API_KEY`, the configurable model alias, timeouts, and bounded retry settings through validated environment settings. Secrets belong in a local ignored environment file, with placeholders documented separately. No OpenAI API key is required.

Treat `deepseek-chat` as an initial candidate alias, not a verified model choice. After implementation is authorized, verify availability, a complete tool-call round trip, structured-output behavior, and compatibility with the chosen agent configuration. Keep dependency versions and provider capability evidence separate from assumptions.

Use the same configured model for every agent initially. Prefer supported structured output; if that combination is unavailable, use constrained parsing and validation with at most one bounded repair attempt. A validation failure must be visible to the parent workflow.

## 5. Agent responsibilities

| Component | Responsibility | Result |
| --- | --- | --- |
| Main supervisor | Delegate investigations, reconcile findings, and propose the next step | Resolution proposal or request for missing information |
| Support specialist | Establish order facts and relevant customer history | Verified facts and missing information |
| Logistics specialist | Investigate delivery and feasible replacement options | Carrier evidence, stock, arrival estimates, and uncertainty |
| Payments specialist | Investigate payment state and prior remedies | Payment facts and eligibility findings |
| Policy layer | Apply deterministic authorization and remedy rules | Allow, require approval, deny, or escalate |
| Action executor | Perform only an authorized simulated action | Durable execution receipt |

Specialists receive scoped assignments and allowed record identifiers. They return findings and evidence references, rather than their full conversation history. Simple lookups remain ordinary tools.

Identity and record ownership come from trusted application context. LLM output cannot establish customer identity, grant access, or override policy.

## 6. Contracts and state

Define validated contracts before prompts:

- Case request: case and order identifiers, trusted customer context, message, reference time, and requested deadline.
- Specialist task: question, relevant facts, authorized records, and remaining budget.
- Specialist result: completion status, findings, evidence references, uncertainty, and missing inputs.
- Resolution proposal: proposed outcome, explanation, supporting evidence, and optional action details.
- Policy decision: allowed transition, applicable rule, approval requirement, and reason.
- Approval record: trusted reviewer identity, decision, exact proposal version, and timestamp.
- Action request and result: stable idempotency key, validated parameters, execution status, and receipt.

Represent money consistently and use timezone-aware dates. Persist business findings and decisions without depending on hidden model reasoning.

Use explicit case states such as investigating, needs information, awaiting review, approved, rejected, completed, and failed. Document allowed transitions, including what happens when additional information arrives or a proposal changes.

## 7. Human-in-the-Loop

Human review is part of the proposed MVP. A policy decision determines whether an action may proceed automatically, must wait for approval, or must be escalated because evidence is insufficient or contradictory. Business thresholds remain to be defined in the fixtures or configuration.

Before a review-required action, persist the case and interrupt the workflow. Present the proposed remedy, evidence, uncertainties, and policy reason through reusable application functions. Approval and rejection come from a trusted Python caller; a review UI is deferred.

Approval authorizes only the exact stored proposal. Any change to action details invalidates it. Rejection prevents that action; escalation with no executable proposal remains unresolved until a reviewer supplies a decision or additional information. The model cannot approve its own request.

Resume a persisted case after a process restart. A unique action ledger entry and transactional execution must prevent duplicate simulated remedies when approval or resumption is retried. Graph checkpoints alone do not guarantee exactly-once side effects.

## 8. Execution and recovery

The intended flow is request validation, bounded investigation, proposal validation, deterministic policy evaluation, human review when required, authorized simulated execution, and final reporting.

Track per-agent iterations, shared model-call usage, bounded retries, and a case deadline in application code. Retry only suitable transient failures within the remaining budget. Return explicit needs-information, escalation, or failure outcomes rather than inventing evidence.

Start with isolated specialist invocation state and sequential delegation. Add concurrent read-only investigations only when their independence and shared budget handling are verified. Do not allow concurrent mutation or simultaneous resumption of the same case.

Keep a separate action ledger with unique idempotency keys and stored receipts. Reject key reuse with different parameters. Define recovery for a completed action whose workflow checkpoint was not yet saved.

## 9. Proposed implementation structure

The following paths are proposals; source directories and files do not currently exist.

| Proposed path | Responsibility |
| --- | --- |
| `main.py` | Direct script entry point and reference demonstration |
| `pyproject.toml`, `uv.lock` | uv-managed dependencies and resolved versions |
| `src/multi_agent_supervisor/config.py` | Validated environment settings |
| `src/multi_agent_supervisor/models.py` | Shared LangChain `ChatDeepSeek` factory |
| `src/multi_agent_supervisor/contracts.py` | Request, finding, proposal, approval, and action schemas |
| `src/multi_agent_supervisor/agents/` | Supervisor and specialist definitions |
| `src/multi_agent_supervisor/tools/` | Specialist wrappers and business tools |
| `src/multi_agent_supervisor/workflow/` | State, graph, checkpoints, and review transitions |
| `src/multi_agent_supervisor/domain/` | Deterministic policy and authorized actions |
| `src/multi_agent_supervisor/adapters/` | Synthetic records, interfaces, and action ledger |
| `src/multi_agent_supervisor/application.py` | Case lifecycle functions used by the script |
| `tests/` | Offline behavior tests and explicitly selected live evaluations |

Introduce modules as their responsibilities are implemented. Document the actual final tree in `docs/STRUCTURE.md` after implementation and verification, according to project instructions.

## 10. Delivery stages

| Stage | Goal | Exit evidence |
| --- | --- | --- |
| 0. Review the new plan | Resolve scope and receive explicit authorization to implement | User confirms the plan and authorizes coding |
| 1. Foundation and DeepSeek verification | Establish uv environment and verify `ChatDeepSeek` | Reproducible environment and recorded live capability checks |
| 2. Contracts and synthetic domain | Implement records, policies, and simulated actions | Deterministic offline behavior and duplicate-action protection |
| 3. Supervisor and subagents | Delegate investigations and produce grounded proposals | Scoped tool calls and validated evidence-backed results |
| 4. Stateful workflow and human review | Persist, interrupt, approve/reject, and resume | Restart and repeated-resume checks without duplicate actions |
| 5. Evaluate the MVP | Demonstrate supported outcomes and failure handling | Passing offline checks and separately recorded live evaluation |
| 6. Optional deeper hierarchy | Add logistics workers if justified by evidence | Measured improvement relative to the simpler hierarchy |

Stages 1 through 5 form the proposed MVP implementation. [TODO.md](TODO.md) defines tasks and completion criteria; none are implemented after the reset.

## 11. Acceptance criteria

| Scenario | Expected outcome |
| --- | --- |
| Missing delivery with feasible replacement | Evidence-backed eligible replacement recommendation |
| Requested deadline is impossible | Honest limitation and supported alternatives |
| Remedy requires approval | Persisted interruption before any action |
| Human rejects the proposal | No execution of the rejected action |
| Proposal changes after approval | Previous approval becomes invalid |
| Evidence is contradictory or incomplete | Request information or escalate without inventing facts |
| Previous remedy exists | Policy prevents an unauthorized duplicate remedy |
| Invalid customer access | Protected records are not returned |
| Provider failure or exhausted budget | Bounded recovery or an explicit failure outcome |
| Process restarts during review or execution | Safe resumption with a durable receipt and no duplicate remedy |

Use deterministic fakes for offline orchestration and policy checks. Live DeepSeek evaluations must be explicitly selected, require credentials, and report the actual configuration and outcomes. Measure correctness, evidence coverage, escalations, latency, calls, and reported usage. Set cost and latency targets after collecting a baseline.

## 12. Current next step

Review the scope, reference scenario, Human-in-the-Loop behavior, and stage order. Implementation remains pending until the user explicitly authorizes it. No source files or dependency setup are part of this documentation revision.
