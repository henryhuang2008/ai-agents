# Simple Reflection Agent — Revised Plan

Status: Implemented on 2026-12-13. The active workflow uses mock business tools
and no RAG or runtime example files. This plan supersedes
[the previous plan](archive/v1/plan.md).

## What is a Reflection Agent?

A Reflection Agent drafts an answer, checks it against available facts and explicit
criteria, and revises it when specific problems are found:

**Draft → Review → Revise if needed → Verify → Answer**

Use reflection when a response needs interpretation, comparison of valid options,
or repair after a failed check. Clear lookups and explicit eligibility rules can
finish directly. Missing facts call for clarification; unresolved conflicts and
approval limits call for human review. An extra review is useful only when it
catches meaningful errors, and it does not guarantee correctness.

## Why this project keeps intent

**Intent classification is useful for this workflow, but it is not a requirement
of the Reflection Pattern.** Reflection evaluates the agent's own draft against
the original user question, tool facts and response requirements. It can do this
without a separate intent label.

This project keeps intent to select the necessary tools and an appropriate path.
For example, tracking needs an order lookup, eligibility needs support-rule checks,
and choosing among several eligible options benefits from a tailored answer.

| Decision | Question being answered | Responsible component |
| --- | --- | --- |
| Routing and tool selection | What does the user want, and which workflow should handle it? | Extracted intent, tool facts and Python routing rules |
| Reflection | Does this actual draft meet the user's request and the available facts? | Draft validation and DeepSeek review |
| Revision | What must change after a failed check? | Specific review issues and required changes |

Selecting the `reflect` route starts drafting and review; it does not mean the
draft is already known to be wrong. A passing review needs no revision. A failed
review causes revision and another check while budget remains; exhaustion produces
a human-review summary. Model or tool failures produce a technical failure.

Every DeepSeek-generated answer draft in the current workflow receives review.
The `direct` and `rules` paths construct and validate deterministic answers, so they
usually skip model drafting and review. Request understanding still uses DeepSeek.
A simple answer that fails a repairable check can enter reflection as well.

## Intent and eligible options: how the route is chosen

**Intent describes what the user wants. Eligible options describe which support
requests or assessments meet the recorded business conditions. The route decides
how the workflow handles that combination.**

### Intent is selected by DeepSeek

At the start of each run, the graph calls:

```python
request = llm.understand(state["user_message"])
```

DeepSeek selects a predefined intent label from the question. The labels are fixed,
but their selection is dynamic; the application does not assign every question
`intent="recommendation"`.

| User question | Expected intent |
| --- | --- |
| "Where is order ORD1001?" | `tracking` |
| "Can I return order ORD1003?" | `return` |
| "Which support option should I choose for ORD1002?" | `recommendation` |

These are intended interpretations, not a guarantee that the model classifies every
wording correctly. The extracted request is validated against the allowed schema.
Intent stays unchanged during that run, including reflection. A new call to
`run_agent()` extracts intent again. `decision.route` can change during a run if a
simple answer needs content review. Understanding intent is separate from reviewing
a drafted answer.

### Eligible options are calculated by tools

The read-only `check_support_options` tool applies explicit Python rules to the
mock order store. Customer statements cannot overwrite those recorded facts.

| Option | Conditions in the current mock rules |
| --- | --- |
| `return_request` | Delivery within 30 days, unopened condition, original packaging and proof of purchase |
| `warranty_assessment` | Delivery within 365 days and a recorded mechanical failure |
| `protection_assessment` | Delivery within 730 days, a recorded standard/plus plan and recorded damage |

Each option has `eligible=True`, `False`, or `None`. `True` means all required
conditions are satisfied. `False` means at least one condition fails. `None` means
no condition is known to fail, but necessary facts are missing. Eligibility permits
a request or assessment; it does not approve a refund or guarantee service.

The router counts only confirmed eligible options:

```python
available = [o.kind for o in support.options if o.eligible is True]
```

For ORD1002, the recorded delivery age is 45 days, damage is a mechanical failure,
and protection is plus. A return is unavailable; warranty and protection assessments
are eligible:

```python
available = ["warranty_assessment", "protection_assessment"]
len(available)  # 2
```

### When this combination selects the reflection path

After authority, conflict and missing-information checks, the current routing rule is:

```python
if request.intent == "recommendation" and len(available) > 1:
    return Decision(
        route="reflect", reason="A recommendation must compare valid support options."
    )
```

This is a project-specific routing heuristic, not a definition of reflection or a
judgment about draft quality. It chooses when to generate and review a tailored
answer. The reviewer evaluates the actual output before deciding whether revision
is needed. Keeping this selective routing behavior matches the project goal of
using reflection when useful; no application-code change is required for this
clarification.

| Situation | Route |
| --- | --- |
| Recommendation with more than one eligible option and all relevant facts known | `reflect`: draft, validate, review and revise if needed |
| Recommendation with zero or one eligible option and all relevant facts known | `rules`: explain the calculated result |
| Simple tracking or eligibility question | `direct` or `rules`; multiple options alone do not require reflection |
| Missing order reference, unknown order, or necessary support facts | `clarify` |
| Approval limit, policy exception, or unresolved evidence conflict | `human_review` |

Zero confirmed eligible options does not automatically mean all options are denied.
For example, "Which support option should I choose for ORD1001?" produces zero
confirmed eligible options, but some facts are unknown, so it needs clarification.

For a hypothetical order recorded as delivered 800 days ago, all three time windows
would fail. If the user asked which support option to choose, the router would use
`rules` to explain that none qualifies. This 800-day record is not currently in the
mock store; an unrecognized order ID always needs clarification.

A repairable failure in a simple answer can also switch its route to `reflect`.
Reflection keeps the original intent and tool snapshot, reviews the draft, and
revises only when checks fail, within the configured revision budget.

## 1. Scope and technology

Build a small customer-support demonstration using **mock data returned by tools**.
A plain `main.py` contains the user question. LangGraph executes the workflow;
LangChain connects DeepSeek and defines the tools.

| Keep | Purpose |
| --- | --- |
| Python 3.12+ and uv | Environment and direct script execution |
| LangGraph | One graph with conditional paths and a bounded revision loop |
| `langchain-deepseek` / `ChatDeepSeek` | Request understanding, drafting, review and revision |
| LangChain Core `@tool` | Typed, read-only mock business tools |
| Pydantic | A small set of request, tool-output, review and result contracts |
| pytest, Ruff and Pyright | Focused correctness, formatting and type checks |

Remove RAG, policy-document loading, embeddings, vector stores, chunking, policy
version catalogs, and document-citation validation. Remove runtime loading of
example tickets and JSON fixture files. Business conditions live as a few explicit
Python constants and checks inside the mock tools.

DeepSeek remains the only application LLM provider. Mock order data is not a mock
LLM: no prewritten assistant answers or runtime offline-provider mode will return.
Test doubles remain confined to tests.

## 2. Input and mock tools

`main.py` should accept one editable question variable, for example:

```python
USER_MESSAGE = (
    "My headphones for order ORD1002 stopped working. "
    "I need them for work tomorrow. Which support option should I choose?"
)
```

Run with `uv run --env-file .env main.py`, or `uv run main.py` when credentials are
already in the environment. No argument parser, example selector, evaluation
scenario selector, or preview-mode controls are needed.

Define two read-only LangChain tools in `integrations/mock_support.py`:

| Tool | Input | Output |
| --- | --- | --- |
| `get_order` | `order_id` | Found/not-found, product, delivery age, condition, tracking, recorded protection and price |
| `check_support_options` | `order_id`, reported problem | Supported assessment/return options, explicit conditions, approval limit, and reasons |

Use a small in-memory order store inside `integrations/mock_support.py`. The second tool checks the
same store and applies compact rules: 30-day return conditions, a 365-day defect
warranty, recorded protection, and a refund approval limit. It returns structured
options rather than policy documents or text search results.

A few mock orders should cover tracking, a routine return, overlapping support
options, and an amount requiring approval. Every result identifies its source as
mock tool data. A missing order returns `found=false`; it never fabricates a new
order or silently uses another order. Unknown details stay unknown.

Use delivery age in days in mock records so demonstrations do not depend on the
machine date. Keep customer statements separate from facts in the tool result.
Tools do not issue refunds, modify orders, send messages, or grant approval.

For the first version, the graph invokes these registered tools with validated
arguments. It does not need an open-ended LLM tool-planning loop. Tracking needs
only `get_order`; eligibility and coverage requests also use `check_support_options`.

## 3. Small workflow

```mermaid
flowchart TD
    A[User question] --> B[Understand intent and order reference]
    B --> C{Enough information to call tools?}
    C -->|No| Q[Ask a focused question]
    C -->|Yes| D[Call read-only mock tools]
    D --> E{Route using tool facts}
    E -->|direct or rules| F[Build and validate a simple answer]
    E -->|clarify| Q
    E -->|human_review| H[Return escalation summary]
    E -->|reflect| G[Draft from tool results]
    F -->|pass| Z[Answer]
    F -->|repairable failure| R[Review against tool results]
    G --> R
    R -->|pass and checks pass| V[Final verification]
    R -->|fail with budget| X[Revise from specific issues]
    X --> R
    R -->|budget exhausted| H
    V --> Z
```

DeepSeek extracts intent, the requested outcome, order reference, and customer
claims into a validated request. It cannot populate verified facts. This may use
one model call even when the eventual route is simple; simple routes avoid
additional drafting/review calls. Missing or invalid extraction produces an
explicit clarification or technical outcome.

Capture the tool results once. Draft, review and revision use that same snapshot;
reflection cannot invent a tool result. Validate every revision before review.
Tool failures and unavailable facts cause clarification, escalation or technical
failure rather than model speculation.

## 4. Keep five route labels, with one router

These are alternative choices, not five mandatory stages. A single Python routing
function handles their precedence and reasons.

| Route | Trigger | Example |
| --- | --- | --- |
| `direct` | A tool result directly answers the request | Return recorded tracking status |
| `rules` | Explicit tool calculations resolve the question | Explain that an unopened item meets return conditions |
| `clarify` | An order reference or necessary detail is missing | Ask for the order ID or correct an unknown ID |
| `reflect` | A tailored explanation/recommendation needs review, or an otherwise answerable draft fails a check | Compare valid warranty/protection options in light of urgency |
| `human_review` | Approval is required, evidence conflicts, or review stays unresolved | Escalate an over-limit refund or disputed delivery |

After tools run, known authority limits and unresolved evidence take precedence
over missing details. Missing facts then take precedence over an answer. Tool
failures are explicit; absence of a result is not proof of ineligibility.

Multiple options alone do not force reflection. A simple eligibility question can
use rules; a request to compare options and recommend a suitable path can reflect.
Urgency alone cannot justify a guaranteed service date. Human review is a terminal
summary, not an actual inbox integration.

## 5. Minimal contracts and reflection checks

Use a compact request model, tool-result models, draft/review models, and a final
result. Graph state holds the request, tool snapshot, route, current draft, review
issues, revision/review counters and final status. Avoid generic policy catalogs,
per-field provenance wrappers, provider plugin hierarchies, and evaluation classes.

The review decision uses the original question, captured tool facts and exact
draft. An intent label can provide context, but it cannot substitute for evaluating
the answer itself. The route selects the process; draft quality determines whether
to deliver or revise.

Review asks whether the response:

- Follows the actual tool facts and explicit business limits.
- Addresses the customer's question and relevant options.
- Avoids invented coverage, approved refunds and guaranteed dates.
- Gives a useful next step within the agent's authority.

Use concise structured issues and required changes. Retain at most two revisions
and three reviews, with validation after each revision and final verification of
the exact reviewed draft. Exhaustion escalates; provider/schema failures return a
technical result. Only a successful final result exposes an approved response.

Use `ChatDeepSeek` JSON output with Pydantic validation. Keep model, key, timeout
and one bounded SDK retry budget in configuration; do not stack a second retry
loop on top. Logs can show the route and review/revision counts without retaining
prompts or secrets. Detailed token ledgers and a benchmark/report subsystem are
outside this simplified version.

## 6. Implemented files

```text
main.py
src/reflection_agent/
  __init__.py
  core/
    __init__.py
    config.py       # Environment settings
    schemas.py      # Compact data contracts
  integrations/
    __init__.py
    deepseek.py     # ChatDeepSeek and structured operation prompts
    mock_support.py # @tool functions, mock store and support rules
  workflow/
    __init__.py
    router.py       # One deterministic routing function
    graph.py        # LangGraph state, nodes and revision loop
tests/
  conftest.py     # Block network access and real credentials in unit tests
  test_tools.py
  test_router.py
  test_llm.py
  test_graph.py
```

Keep six implementation modules grouped by responsibility: `core` holds shared
settings/contracts, `integrations` holds DeepSeek and read-only mock tools, and
`workflow` holds routing and graph execution. LangGraph nodes share `graph.py`;
DeepSeek operations and prompts share `deepseek.py`. Folder organization changes
imports and documentation, while preserving behavior and dependencies.

The complete delivered tree, including current verification and historical
artifacts, is documented in [STRUCTURE.md](STRUCTURE.md).

## 7. Migration and verification

1. Establish the compact contracts and two mock-data tools.
2. Implement the single router and direct/rules/clarification/escalation outputs.
3. Adapt DeepSeek request understanding and reflection helpers to tool snapshots.
4. Wire the small graph and bounded revision loop through `main.py`.
5. Replace fixture/RAG-dependent tests with focused tool and graph tests.
6. Retire obsolete runtime packages, example loaders, evaluation drivers, and stale
   guides after their replacements work. Preserve historical reports and planning
   records as history rather than claiming they verify the new design.

Verify found/unknown orders, missing details, return/warranty boundaries, approval
precedence, simple cases skipping reflection, successful revision, exhausted
review, unsupported promises, tool failures, malformed model output and state
reset. Tests may inject LLM doubles; business data comes through the real mock-tool
implementations. Check source changes with Ruff, Pyright and pytest.

Perform a separately labeled live DeepSeek smoke test only during implementation
verification with configured credentials. Existing live results are historical.
No human quality rating or production benefit is implied by unit tests.

See [todo.md](todo.md) for completed stages and [verification.md](verification.md)
for unit checks and separately labeled live integration results.
