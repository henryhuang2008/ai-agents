# Simplified Reflection Agent — TODO

Status: All seven stages completed and verified on 2026-12-13.
This checklist replaces the earlier implementation sequence; completed work for
that design remains in [archive/v1/todo.md](archive/v1/todo.md).

Scope: Python + uv + LangGraph + LangChain DeepSeek; mock business data through
read-only tools; no RAG, no runtime example files, and no offline LLM provider.
Reference: [plan.md](plan.md).

## Stage 1 — Compact contracts and mock tools

Goal: Make tools the source of business data.

- [x] Reduce contracts to request, tool results, draft, review, graph state and final result.
- [x] Create `integrations/mock_support.py` with a small in-memory mock order store and explicit business constants.
- [x] Implement typed LangChain `@tool` functions `get_order` and `check_support_options`.
- [x] Return found/not-found and unknown fields explicitly; never invent a fallback order.
- [x] Calculate simple return/warranty/protection options from the same mock store.
- [x] Mark results as mock tool data and keep customer claims separate.
- [x] Keep tool operations read-only and independent of the current date.

Done when: tools run without DeepSeek credentials, expose predictable results, and
unknown orders/condition boundaries have focused tests. No JSON example loading is used.

## Stage 2 — One routing function

Goal: Preserve selective reflection with minimal code.

- [x] Implement five labels in one router: direct, rules, clarify, reflect and human_review.
- [x] Apply known approval/conflict checks before missing-detail checks after tool collection.
- [x] Use explicit tools/rules for straightforward answers and one focused clarification path.
- [x] Select reflection for interpretation/recommendation or repairable content failures.
- [x] Do not trigger reflection merely because several options exist.
- [x] Return escalation summaries for restricted or unresolved decisions without taking action.

Done when: the router covers all five outcomes from tool data and gives an explicit
reason; missing facts are not treated as negative eligibility results.

## Stage 3 — Small DeepSeek helper

Goal: Keep the real LLM integration clear and narrow.

- [x] Consolidate `ChatDeepSeek` construction and operation prompts in `integrations/deepseek.py`.
- [x] Extract intent, order reference and customer claims without writing verified facts.
- [x] Draft, review and revise against one serialized tool snapshot.
- [x] Use Pydantic-validated JSON; reject empty, malformed, truncated and inconsistent output.
- [x] Keep credentials/model/timeout in configuration with a single bounded SDK retry budget.
- [x] Keep provider/schema failures explicit; never select a prewritten assistant answer.
- [x] Confine model doubles to tests.

Done when: structured operations validate correctly and failure tests need no network.
There is no provider registry, offline mode, RAG context or policy-citation machinery.

## Stage 4 — Minimal LangGraph and main.py

Goal: Run one user question through the complete workflow.

- [x] Replace example selection with a `USER_MESSAGE` variable in `main.py`.
- [x] Connect understanding, validated tool calls, routing and terminal simple paths.
- [x] Call only the tools needed by the understood request.
- [x] Add draft → validation → review → optional revision → final verification.
- [x] Limit reflection to two revisions and three reviews; every revision must be checked.
- [x] Preserve a single tool snapshot and all authority constraints across the loop.
- [x] End clarification and escalation runs; return technical failures without partial answers.
- [x] Print a concise result, route reason and reflection counts.

Done when: `uv run --env-file .env main.py` handles tool-grounded requests, simple
routes skip drafting/review, and failed final review escalates at its limit.

## Stage 5 — Focused verification

Goal: Check the behavior needed for a learning project.

- [x] Test tool found/not-found, unknown facts and inclusive business-rule boundaries.
- [x] Test the five routes, authority precedence and overlapping options without automatic reflection.
- [x] Test that request extraction cannot override tool facts.
- [x] Test a missed option being corrected, an unsupported promise being rejected, and review exhaustion.
- [x] Test tool failure, invalid model output, provider failure and independent-run state reset.
- [x] Confirm draft/review/revision use the same tool results.
- [x] Run Ruff, Pyright and pytest with no network in unit tests.
- [x] If credentials are configured, run and separately record a bounded live smoke check.

Done when: meaningful checks pass; mocked model outputs and live results are labeled
separately, and no production-quality or human-assessment claim is fabricated.

## Stage 6 — Retire the old design and update guides

Goal: Leave a small project that matches the new plan.

- [x] Migrate into the proposed small file layout after the replacement paths work.
- [x] Remove the RAG package, policy catalogs and document-citation code from the active workflow.
- [x] Remove runtime dependencies on `examples/` and old evaluation fixtures.
- [x] Retire obsolete example/evaluation/preview entry paths and tests tied only to them.
- [x] Keep historical reports and archived plans clearly separate from current verification.
- [x] Update README and STRUCTURE.md to the delivered layout and tool-based run instructions.
- [x] Keep `.env` ignored and preserve the existing uv-managed environment.
- [x] Recheck imports, direct script execution and the final checklist.

Done when: understanding the project requires only `main.py` and a handful of
focused modules, all facts come through mock tools, and no RAG or example-file
path is needed to run it.

## Planning history

- [x] Rewrite plan.md for tool-based mock data and no RAG.
- [x] Replace the old stage checklist with this simpler implementation sequence.
- [x] Preserve the previous plan and completion history under docs/archive/v1/.
- [x] State the migration status explicitly (planning then, implemented now).

## Stage 7 — Organize the package

Goal: Make responsibilities visible without adding implementation layers.

- [x] Group settings and schemas under `core/`.
- [x] Group DeepSeek and mock tools under `integrations/`.
- [x] Group routing and LangGraph under `workflow/`.
- [x] Update imports, test patch targets and the direct script entry point.
- [x] Synchronize README, plan, structure and the parent architecture reference.
- [x] Verify package imports, Ruff, formatting, Pyright and the existing offline suite.

Done when: the same six implementation modules have clear locations and all
existing behaviors pass verification. No compatibility wrappers or new services
are introduced.
