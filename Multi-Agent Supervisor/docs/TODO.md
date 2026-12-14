# Implementation TODO

Updated: 2026-12-12.

Status: planning only. The previous code was deleted. All implementation tasks below are pending; historical scaffold checks do not count as completion for the new project.

The source of scope and decisions is [PLAN.md](PLAN.md). Use LangChain `langchain-deepseek` and `ChatDeepSeek` for DeepSeek. Keep `main.py` as a plain script and use uv for Python and dependency management.

## Stage 0: Review and authorization

Goal: settle the revised design before recreating any implementation.

- [ ] Confirm the revised scope and proposed retail reference scenario.
- [ ] Confirm the supervisor and three specialist responsibilities.
- [ ] Confirm approval, rejection, and evidence-escalation behavior.
- [ ] Receive explicit user approval of `PLAN.md` and `TODO.md` and authorization to begin implementation.

Done when: the plan is reviewed and the user explicitly authorizes coding. Until then, changes remain limited to documentation.

## Stage 1: Foundation and LangChain DeepSeek verification

Dependency: Stage 0.

- [ ] Initialize the Python 3.12 project and package using uv.
- [ ] Add LangChain, `langchain-deepseek`, LangGraph, settings validation, and required persistence dependencies.
- [ ] Add appropriate lint, type-check, and test tools; generate `uv.lock` through uv.
- [ ] Create the plain `main.py` starter without a CLI framework.
- [ ] Add settings, placeholder environment documentation, and ignore rules for secrets and generated state.
- [ ] Implement one shared `ChatDeepSeek` model factory with configurable alias, timeout, and retry limits.
- [ ] Verify offline startup and clear handling of missing credentials or invalid settings.
- [ ] Add a separately invoked live smoke script and verify a basic DeepSeek response.
- [ ] Verify a complete model-to-tool-to-model round trip through LangChain DeepSeek.
- [ ] Verify structured-output behavior with the intended tool configuration and document the validated response approach.
- [ ] Record dependency versions, model alias, observed capabilities, and limitations in the documentation.

Deliverables: project metadata, generated lockfile, startup script, settings, model factory, smoke script, and capability evidence.

Done when: installation is reproducible and real provider checks establish the capabilities needed by the supervisor. Local client construction alone is insufficient.

## Stage 2: Contracts and synthetic business layer

Dependency: Stage 1 foundation. Offline domain work can proceed while live capability verification is pending, after implementation is authorized.

- [ ] Define validated case, specialist task/result, proposal, policy, approval, and action contracts.
- [ ] Define case states, evidence references, uncertainty, and required-input statuses.
- [ ] Validate consistent money representation and timezone-aware deadlines.
- [ ] Define adapter interfaces for orders, carrier records, inventory, and payments.
- [ ] Add stable synthetic records for the reference case and failure scenarios.
- [ ] Enforce customer ownership and allowed-record scope in business lookups.
- [ ] Define and document concrete refund, replacement, approval, and escalation rules.
- [ ] Implement deterministic policy evaluation.
- [ ] Implement simulated refund and replacement actions.
- [ ] Add a transactional action ledger with unique keys and durable receipts.
- [ ] Reject conflicting key reuse and prevent duplicate remedies under policy.
- [ ] Verify meaningful policy boundaries, record access, repeated execution, and rollback behavior offline.

Deliverables: contracts, fixture adapters, domain policy, simulated executor, ledger, and relevant behavior tests.

Done when: business behavior is deterministic without an LLM, protected records stay scoped, and retries cannot duplicate a simulated remedy.

## Stage 3: Supervisor and specialist agents

Dependency: Stage 1 capability verification and Stage 2 contracts and adapters.

- [ ] Implement read-only order, carrier, inventory, and payment tools.
- [ ] Implement support, logistics, and payments specialists using LangChain agents and the shared `ChatDeepSeek` factory.
- [ ] Expose specialists as supervisor-callable tools with validated inputs and returns.
- [ ] Define relevant context selection and isolated specialist invocation state.
- [ ] Validate findings and evidence references before accepting results.
- [ ] Implement the main supervisor's delegation and resolution proposal behavior.
- [ ] Handle missing inputs, conflicting evidence, failed specialists, and malformed output explicitly.
- [ ] Enforce per-agent iteration limits, shared call budgets, deadlines, and bounded repair/retry behavior in application code.
- [ ] Verify routing, context boundaries, budget exhaustion, and validation failures with deterministic fakes.
- [ ] Evaluate live tool delegation separately and record its results.
- [ ] Add concurrent read-only investigations only if needed and verified against shared budgets and isolated state.

Deliverables: agent definitions, business tools, specialist wrappers, budget handling, and delegation evidence.

Done when: the reference case yields a grounded proposal or explicit unresolved outcome. Agent output cannot directly authorize action execution.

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
- [ ] Connect `main.py` to a synthetic demonstration through application functions.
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

Review and refine the plan. Do not begin Stage 1, recreate deleted code, or run dependency setup until the user explicitly authorizes implementation.
