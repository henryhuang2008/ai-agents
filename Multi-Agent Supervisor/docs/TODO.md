# Implementation TODO

Updated: 2026-12-17.

Status: Stages 0 through 3 core work are complete. `main.py` runs the supervisor and all three subagents; the live reference case finished with `needs_information` in eight model calls. Persistent Human-in-the-Loop and execution integration remain Stage 4 work.

The source of scope and decisions is [PLAN.md](PLAN.md). Use LangChain `langchain-deepseek` and `ChatDeepSeek` for DeepSeek. Keep `main.py` as a plain script and use uv for Python and dependency management.

## Stage 0: Review and authorization — complete

Goal: settle the revised design before recreating any implementation.

- [x] Confirm the revised scope and proposed retail reference scenario.
- [x] Confirm the supervisor and three specialist responsibilities.
- [x] Confirm approval, rejection, and evidence-escalation behavior.
- [x] Receive explicit user approval of `PLAN.md` and `TODO.md` and authorization to begin implementation.

Done when: the plan is reviewed and the user explicitly authorizes coding. Until then, changes remain limited to documentation.

## Stage 1: Foundation and LangChain DeepSeek verification — complete

Dependency: Stage 0.

- [x] Initialize the Python 3.12 project and package using uv.
- [x] Add LangChain, `langchain-deepseek`, LangGraph, settings validation, and required persistence dependencies.
- [x] Add appropriate lint, type-check, and test tools; generate `uv.lock` through uv.
- [x] Create the plain `main.py` starter without a CLI framework.
- [x] Keep integration verification in the standalone smoke script; use `main.py` for the actual case workflow.
- [x] Add settings, placeholder environment documentation, and ignore rules for secrets and generated state.
- [x] Implement one shared `ChatDeepSeek` model factory with configurable alias, timeout, and retry limits.
- [x] Verify clear startup failure for missing credentials or invalid settings without making a provider request.
- [x] Add a separately invoked live smoke script.
- [x] Verify a basic DeepSeek response through the integration checks, now separately invoked through the smoke script.
- [x] Verify a complete model-to-tool-to-model round trip through LangChain DeepSeek.
- [x] Verify standalone structured output and document the live results in `docs/INTEGRATION.md`.
- [x] Validate LangChain `ToolStrategy` structured results alongside specialist and supervisor tools in a live case.
- [x] Record dependency versions, candidate model alias, and unverified capability limitations in the documentation.

Deliverables: project metadata, generated lockfile, startup script, settings, model factory, smoke script, and capability evidence.

Done when: installation is reproducible and real provider checks establish the capabilities needed by the supervisor. Local client construction alone is insufficient.

## Stage 2: Contracts and synthetic business layer — complete

Dependency: Stage 1 foundation. Offline domain work can proceed while live capability verification is pending, after implementation is authorized.

- [x] Define validated case, specialist task/result, proposal, policy, approval, and action contracts.
- [x] Define case states, evidence references, uncertainty, and required-input statuses.
- [x] Validate consistent money representation and timezone-aware deadlines.
- [x] Define adapter interfaces for orders, carrier records, inventory, and payments.
- [x] Add stable synthetic records for the reference case and failure scenarios.
- [x] Enforce customer ownership and allowed-record scope in business lookups.
- [x] Define and document concrete refund, replacement, approval, and escalation rules.
- [x] Implement deterministic policy evaluation.
- [x] Implement simulated refund and replacement actions.
- [x] Add a transactional action ledger with unique keys and durable receipts.
- [x] Reject conflicting key reuse and prevent duplicate remedies under policy.
- [x] Verify meaningful policy boundaries, record access, repeated execution, and rollback behavior offline.

Deliverables: contracts, fixture adapters, domain policy, simulated executor, ledger, and relevant behavior tests.

Done when: business behavior is deterministic without an LLM, protected records stay scoped, and retries cannot duplicate a simulated remedy.

## Stage 3: Supervisor and specialist agents — core complete

Dependency: Stage 1 capability verification and Stage 2 contracts and adapters.

- [x] Implement read-only order, carrier, inventory, and payment tools.
- [x] Implement support, logistics, and payments specialists using LangChain agents and the shared `ChatDeepSeek` factory.
- [x] Expose specialists as supervisor-callable tools with validated inputs and returns.
- [x] Define relevant context selection and isolated specialist invocation state.
- [x] Validate structured findings, retrieved evidence references, required source coverage, and case identifiers before accepting results.
- [x] Implement the main supervisor's delegation and resolution proposal behavior.
- [x] Handle missing inputs, conflicting evidence, failed specialists, and malformed output explicitly; discard a proposed remedy when a specialist still needs information.
- [x] Enforce per-agent iteration limits, shared call budgets, deadlines, and bounded repair/retry behavior in application code.
- [x] Verify routing, context boundaries, budget exhaustion, validation failures, single schema repair, and repeated delegation with deterministic fakes.
- [x] Evaluate live tool delegation and record results in `INTEGRATION.md`.

Concurrent specialist execution is deferred. The current implementation deliberately serializes specialist sessions, including when the model requests several tools in one message.

Deliverables: agent definitions, business tools, specialist wrappers, budget handling, and delegation evidence.

Done when: the reference case yields a grounded proposal or explicit unresolved outcome. Agent output cannot directly authorize action execution.

Completion evidence: 28 offline tests passed, Ruff lint passed, type checks passed for 19 package source files, and changed Python files passed formatting checks. The live `main.py` run called support, logistics, and payments, validated all returned schemas, and finished with `needs_information` without an action. This is one reference-case evaluation, not the full Stage 5 scenario suite.

## Stage 4: Persistent workflow and Human-in-the-Loop

Dependency: Stage 3.

- [ ] Define workflow state and allowed transitions, including needs-information and escalation paths.
- [ ] Build the outer LangGraph workflow for investigation, policy, review, execution, and finalization.
- [ ] Add SQLite checkpointing, case/thread identifiers, and resource cleanup.
- [ ] Add reusable case lifecycle functions for starting, inspecting, approving, rejecting, and resuming cases.
- [ ] Persist and interrupt before policy-required approval or unresolved human review.
- [ ] Present evidence, uncertainty, remedy details, and policy reasons to the trusted application caller.
- [ ] Record trusted reviewer identity and bind decisions to the exact proposal version.
- [ ] Invalidate approval when action details change and prevent rejected actions from executing.
- [ ] Resume after restart and prevent simultaneous mutation or resumption of the same case.
- [ ] Use the ledger at the execution boundary and recover from actions completed before checkpoint updates.
- [ ] Record useful structured events and reported usage while omitting secrets and unnecessary customer data.
- [x] Connect `main.py` to a synthetic investigation and policy demonstration through application functions. Persistent approval/resumption is still pending.
- [ ] Verify rejection, approval, proposal changes, restarts, repeated approval/resume, and duplicate-action prevention.

Deliverables: graph, state, checkpointing, review functions, execution integration, and script demonstration.

Done when: a case can pause for a human, survive a restart, and resume to the correct outcome without duplicating a remedy. A UI is not required for this stage.

## Stage 5: Evaluate and document the MVP

Dependency: Stage 4.

- [ ] Turn the acceptance scenarios in `PLAN.md` into expected outcomes and evidence requirements.
- [ ] Cover replacement, impossible deadlines, prior remedies, approval thresholds, contradictory evidence, and unauthorized access.
- [ ] Cover provider/adapter failures, malformed results, exhausted budgets, restarts, and repeated actions.
- [ ] Keep default tests offline with deterministic fakes and outcome-based assertions.
- [ ] Require explicit opt-in for live model evaluations and keep them outside default test runs.
- [ ] Run and record live DeepSeek evaluations using the verified configuration.
- [ ] Measure resolution correctness, evidence coverage, escalation rate, latency, model calls, and available usage data.
- [ ] Establish practical cost and latency targets from the measured baseline.
- [ ] Run appropriate lint, formatting, type, and behavior checks before marking implementation tasks complete.
- [ ] Reproduce installation and demonstration from documented steps and the generated lockfile.
- [ ] Update setup instructions, architecture, application function contracts, and specialist-extension guidance.
- [ ] Document actual implemented paths in `docs/STRUCTURE.md` after completion; follow the project documentation-sync requirements.

Deliverables: evaluation evidence, verified checks, usage documentation, and actual final structure.

Done when: the proposed MVP acceptance criteria pass and documentation clearly distinguishes offline checks, live checks, and unresolved limitations.

## Stage 6: Optional deeper hierarchy

Dependency: Stage 5; outside the required MVP.

- [ ] Identify logistics cases that justify separate delivery-investigation and replacement-planning workers.
- [ ] Record a baseline with the simpler logistics specialist.
- [ ] Introduce a logistics supervisor and its workers while preserving the parent-facing tool contract.
- [ ] Propagate budgets and deadlines and enforce a delegation depth limit.
- [ ] Compare quality, latency, and model usage against the baseline.
- [ ] Retain the extra level only if the measured benefit justifies the complexity.

Done when: the third level improves the selected cases and preserves contracts and operational limits.

## Current next action

Continue with Stage 4 persistence, trusted approval/rejection, and resumption when authorized. `main.py` already runs the supervisor and specialist investigation; it stops at a validated proposal and policy outcome.
