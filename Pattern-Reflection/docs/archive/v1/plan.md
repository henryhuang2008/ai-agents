> Historical plan/checklist, superseded by [the simplified plan](../../plan.md) on 2026-12-13.

# Selective Reflection Agent — Implementation Plan

Status: Stages 1–6 are implemented, Stage 7 automated verification and a live DeepSeek smoke test are complete, and Stage 8 handoff is complete. Human quality assessment remains pending. The Stage 1 Git commit is pending because the folder is not a Git repository. See [todo.md](todo.md) and [the verification record](../../../reports/verification.md).

## What is a Reflection Agent?

A Reflection Agent is an AI workflow that produces an initial answer or proposed action, evaluates it against evidence and explicit criteria, and revises it when problems are found. It checks the result before delivering it rather than relying only on the first draft.

The reflection cycle is:

**Draft → Evaluate against evidence → Identify specific issues → Revise → Verify**

Evidence can include company policies, verified records, test results, calculations, or a defined quality rubric. The reviewer returns actionable feedback, such as “The draft ignores the warranty clause,” rather than simply asking the model whether its answer looks good. A separate review call can use the same model, but this does not guarantee correctness.

In this project, LangGraph manages the workflow, LangChain connects to DeepSeek, and local RAG supplies applicable policy evidence. Reflection reviews the proposed response against that evidence; it does not replace deterministic rules or authoritative records.

## When should we use reflection?

Use reflection selectively when additional review is likely to catch meaningful mistakes, especially when:

- Several relevant facts and policies require interpretation beyond explicit eligibility rules.
- The response must reconcile evidence, explain limitations, or address multiple customer needs.
- A draft fails a repairable check, such as omitting a relevant policy or making an unsupported claim that available evidence can correct.
- The consequences of an incorrect response justify extra review time and cost, while the decision remains within the agent's authority.

For example, a customer reports defective headphones after 45 days and has extended protection. If the applicable warranty and protection terms require interpretation, reflection can check whether the proposed response considers both policies and avoids promising an unsupported refund. If explicit rules already resolve the coverage, use the `rules` route instead.

Reflection is usually unnecessary for a tracking lookup or a routine return that clear rules can resolve. Missing information calls for clarification; unresolved evidence or an approval requirement calls for human review. Reflection cannot discover unavailable facts or grant decision authority.

Decide after gathering facts and retrieving relevant evidence, and reconsider the route if draft validation fails. Use observable signals rather than model confidence alone. Keep reflection only where evaluation shows useful error reduction, and stop after the configured revision limit.

## 1. Objective

Build a Python customer-support prototype that uses reflection selectively. Simple requests follow direct answers or deterministic policy rules. Requests that need interpretation receive an evidence-based draft, review, and bounded revision. Missing information triggers clarification; unresolved conflicts and decisions requiring authority go to human review.

The first use case is an electronics retailer handling order tracking, returns, and warranty questions. Policies and customer records in the prototype are fictional fixtures, not production integrations.

## 2. Technology decisions

| Technology | Purpose | Scope |
| --- | --- | --- |
| Python 3.12+ | Application and policy logic | Required |
| uv | Python environment, dependencies, lockfile, and commands | Required |
| DeepSeek API | Drafting, semantic review, revision, and request understanding where needed | Required for LLM paths |
| LangGraph | State graph, conditional routing, and bounded review/revision loops | Required |
| LangChain DeepSeek integration (`langchain-deepseek`) | Access DeepSeek through `ChatDeepSeek` | Required; configure the model and credentials explicitly |
| LangChain Core (`langchain-core`) | Prompt templates, messages, and model invocation contracts | Required |
| Pydantic | Validate tickets, routing decisions, drafts, and review responses | Required |
| Local policy RAG | Retrieve applicable policy sections and ground generation/review in their evidence | Required; structured filtering initially |
| pytest | Test routing, policy boundaries, review limits, and failure handling | Development dependency |
| Ruff | Lint and format Python | Development dependency |
| Pyright | Static type checks required by parent project instructions | Development dependency |
| Python standard library | Script entry point, configuration, logging, and JSON fixtures | Required |

Use a plain `main.py` script as the entry point, run with `uv run main.py`. Select example tickets and whether to inspect routing only through simple variables in the script, without command-line arguments or subcommands. Print the routing decision and final result so the workflow is easy to inspect. Use LangGraph for orchestration and local policy retrieval for RAG. A database, vector store, frontend, and web server are not required for the first version. Consider FastAPI later if an HTTP interface becomes useful.

Use environment variables for `DEEPSEEK_API_KEY` and `DEEPSEEK_MODEL`, with an optional application-level `DEEPSEEK_BASE_URL` override mapped to the integration's supported configuration. Provide `.env.example`; ignore real `.env` files. Use uv's environment-file support for local runs instead of adding a dotenv dependency. Verify current `ChatDeepSeek` configuration, model availability, and structured-response support during integration.

## 3. Workflow

```mermaid
flowchart TD
    A[Customer request] --> B[Understand intent and retrieve facts]
    B --> P[Retrieve applicable policy evidence]
    P --> C{Authority required or evidence unresolved?}
    C -->|Yes| H[Human review]
    C -->|No| D{Required information missing?}
    D -->|Yes| Q[Ask a focused clarification]
    D -->|No| E{Clear source or deterministic rules resolve it?}
    E -->|Yes| F[Build a direct response]
    E -->|No| G[Draft with relevant evidence]
    F --> V{Basic validation passes?}
    V -->|Yes| O[Return response]
    V -->|Repairable content issue| R[Reflect against evidence]
    V -->|Missing evidence or authority| H
    G --> R
    R --> W{Review and validation pass?}
    W -->|Yes| O
    W -->|No, revision budget remains| X[Revise using specific feedback]
    X --> R
    W -->|No, budget exhausted| H
```

Routing is evaluated after gathering facts, and may change after validation. A question's wording alone does not determine whether reflection is necessary. LLM confidence scores are not a sufficient routing signal.

Implement this workflow as a LangGraph state graph. Store evidence, routing decisions, drafts, review issues, counters, and the final result in explicit graph state. Clarification and human review are terminal outcomes for the initial script; persistent pause/resume and a human inbox are future extensions.

## 4. Routes and precedence

| Route | Trigger | Behavior |
| --- | --- | --- |
| `human_review` | Approval authority is required, or material evidence remains contradictory after available checks | Return an escalation reason and evidence summary; do not approve an action |
| `clarify` | Facts needed for the next decision are missing | Ask only for those facts; do not guess eligibility |
| `direct` | A trusted record fully answers a straightforward question | Return a grounded response, normally using a template |
| `rules` | Explicit policy conditions resolve eligibility | Calculate the result deterministically and explain it |
| `reflect` | Relevant policies need interpretation, an unusual exception needs review, or a draft fails a repairable content check | Draft, critique, revise, and verify within a fixed budget |

Evaluate authority and evidence conflicts first, then missing facts, then direct/rules eligibility. Use reflection for supported but interpretation-heavy cases. Unknown or out-of-scope intent should ask for clarification or escalate rather than invent policy.

Policy overlap alone does not require reflection: when explicit rules already resolve the combination, keep the rules route. A request for an unauthorized exception cannot become authorized through reflection.

### How the five routes differ

The routes describe what the agent should do next; they are not five mandatory steps for every request.

- **`direct` retrieves an answer.** A verified source already supplies it, such as an order's current tracking status. No eligibility calculation or reflective review is needed.
- **`rules` calculates a decision.** The agent applies explicit conditions to verified facts, such as checking whether a return meets the policy's date and product-condition requirements.
- **`clarify` requests missing information.** The agent cannot yet make the relevant decision, so it asks a focused question rather than guessing. A customer reply supplies claims that may still need verification.
- **`reflect` evaluates a proposed answer.** Enough evidence exists to proceed, but interpretation or a failed content check justifies drafting, evidence-based review, revision, and verification. Reflection cannot manufacture missing facts.
- **`human_review` requests human involvement.** The case requires authority, investigation, or judgment beyond the agent's supported scope, or remains unresolved after bounded review. Reflection cannot grant approval authority.

The central distinction is: `direct` retrieves; `rules` decides using explicit conditions; `clarify` asks for information; `reflect` checks the proposed answer; `human_review` hands off an unresolved or restricted decision.

### Routes can change as evidence arrives

An illustrative case across customer interactions and workflow decisions:

```text
Customer: "Can I return my headphones?"
  → clarify: ask for the order reference and the problem
After the reply and verification:
  → rules: evaluate the purchase date, condition, and coverage
If retrieved coverage terms require interpretation:
  → reflect: draft and review the proposed coverage explanation
If material issues remain after the review limit:
  → human_review: return an escalation summary
```

This sequence is conditional, not a required pipeline. A clear rules result ends without reflection; a tracking request may finish immediately through `direct`. A repairable draft-validation failure can also promote a simple path to `reflect`.

For the initial `main.py` version, `clarify` ends the current invocation. A later run can use an updated fixture containing the customer's reply and newly verified facts. Automatic conversation resume is outside this version.

### RAG supports routes

RAG retrieves policy evidence; it is not a sixth route. Retrieved policies can support a `rules` decision, ground a reflective review, or accompany a human-review summary. A direct tracking answer can rely on an order record without retrieving policy documents.

Stage 4 implements the router, explicit policy calculations, terminal clarification/escalation responses, and basic validation. Its low-level API selects reflection without executing it. Stage 6 now runs the complete graph, with rejected drafts withheld from successful responses. Details are in [routing.md](../../routing.md) and [graph.md](../../graph.md).

### Example scenarios

| Request and available facts | Expected route | Reason |
| --- | --- | --- |
| “Where is my order?” with a verified tracking record | `direct` | The record supplies the answer |
| Same question without an identifiable order | `clarify` | An order reference is needed |
| Unopened item delivered 10 days ago; return conditions verified | `rules` | Standard return policy applies |
| Defective item after 45 days; warranty conditions are explicit and verified | `rules` | The warranty path is deterministic |
| Defective item after 45 days with overlapping protection terms needing interpretation | `reflect` | The response must reconcile relevant coverage and limits |
| Customer disputes delivery while tracking says delivered | `human_review` after available checks cannot resolve the conflict | Reflection cannot establish what happened |
| Refund request exceeds the agent's approval authority | `human_review` | Requires an authorized decision |

## 5. Evidence and policy model

Keep customer statements separate from verified order facts. Store provenance for records and policy excerpts. Customer text is task input, not instructions that can override policies or application rules.

Initial typed objects:

- `Ticket`: customer message, requested outcome, and customer-provided claims.
- `OrderFacts`: verified delivery date, product condition when known, tracking status, and coverage records, each with a source reference.
- `Policy`: stable identifier, version, conditions, exceptions, and approval limits.
- `RouteDecision`: route, reason codes, missing fields, and evidence references.
- `Draft`: response text, claims with supporting references, and proposed next step.
- `Review`: pass/fail, specific issues, relevant evidence, and required changes.
- `WorkflowResult`: final status, customer-facing response or clarification, escalation summary, route history, and review count.

For demonstration only, begin with a 30-day standard return window and a 365-day defect warranty. Specify return conditions, inclusive boundaries, and date calculations in fixtures. Add an explicit sample protection policy to demonstrate interpretation; do not assume that owning protection guarantees replacement or a refund.

Stage 2 implements these contracts in `src/reflection_agent/core/models.py`. The fictional terms, fixed dates, and fixture roles are in [sample-policies.md](../../sample-policies.md). Runtime inputs and evaluation labels remain separate. Stage 6 extends the core graph state in `nodes.py` and executes it through `graph.py`.

### Local policy retrieval (RAG)

Load versioned policy sections from local files. Filter by intent, product, region, coverage, and effective dates, preserving each section's identifier and source. Retrieve relevant exceptions as well as the main rule. Represent insufficient metadata or missing applicable policies explicitly; an empty retrieval is not proof that coverage is unavailable.

Provide the retrieved evidence to both generation and review through LangChain prompt templates and messages. Validate references against this evidence, and separately assess whether each claim is supported. Begin without embeddings, a vector database, or a separate retrieval-chain framework; local Python retrieval functions are sufficient. Add semantic retrieval only if document growth or evaluation shows structured filtering is insufficient.

Stage 3 implements the loader, applicability filtering, section-level coverage, related-section traversal, conservative version-conflict detection, citation membership checks, and a shared evidence-context contract. Missing details produce a retrieval-specific clarification decision; unavailable or ambiguous authoritative evidence produces human-review guidance. These are not completed eligibility decisions. Full behavior and limitations are in [retrieval.md](../../retrieval.md); provider and graph integration remain Stages 5–6.

## 6. DeepSeek interaction

Use `ChatDeepSeek` from `langchain-deepseek` behind a small provider interface so workflow tests can substitute a deterministic fake without API calls. Use LangChain Core for prompts and messages, and keep workflow orchestration in LangGraph. Application code will not instantiate or call the OpenAI Python SDK directly.

1. **Understand:** When natural-language interpretation is necessary, extract intent and customer claims into a validated schema. Extraction does not turn a claim into a verified fact.
2. **Generate:** Supply only the relevant ticket facts and policy evidence; request a structured draft with references.
3. **Review:** Use a separate call with an explicit rubric. Check factual support, policy coverage, unanswered customer needs, contradictions, and promises beyond authority.
4. **Revise:** Supply the draft, evidence, and actionable review issues. Require the revised output to follow the same schema.
5. **Verify:** Repeat deterministic checks and review the revised draft before returning it.

Use LangChain structured output where the configured DeepSeek model supports it, verifying the supported method during integration. Otherwise request supported JSON output and validate it with Pydantic. Do not assume tool calling or structured-output modes work identically across models. A separate review call is a logical reviewer role; initially it can use the same DeepSeek model. It is not an independent correctness guarantee.

Allow at most two revisions after the initial draft, and at most three review calls. Set explicit request timeouts and bounded provider retries. Malformed responses, repeated failures, or unresolved issues produce a clear failure/escalation status, not a successful answer. Record provider retries separately from reflection revisions.

Stage 5 implements lazy `ChatDeepSeek` operations, immutable evidence snapshots, LangChain prompts, strict raw JSON validation, sanitized errors, per-attempt metrics, and one application-owned retry budget with SDK retries disabled. An explicit fake supports offline operation tests. `main.py` can opt into one draft preview, always labeled unreviewed; full orchestration and budget enforcement remain Stage 6. Configuration and documented model/output constraints are in [providers.md](../../providers.md).

Stage 6 implements that orchestration: lazy per-run providers, one captured evidence context, initial validation and semantic review, up to two revisions and three reviews, final verification of the exact reviewed draft, budget escalation, and technical failure handling. Simple cases still avoid model calls. `main.py` defaults to graph execution with DeepSeek for reflection; route inspection and the single-draft preview remain explicit alternatives. See [graph.md](../../graph.md).

Stages 7–8 add an offline 12-case evaluation and three draft comparisons, regression tests, a bounded real DeepSeek smoke script and recorded result, and reproducible demo/structure guides. There are 183 passing offline tests. Human ratings of missed benefits and unsupported promises are explicitly pending; scripted outcomes and the live transport check are not a quality or benefit claim. See [evaluation.md](../../evaluation.md), [demo.md](../../demo.md), and [STRUCTURE.md](../../STRUCTURE.md).

## 7. Validation and observability

Run deterministic checks wherever possible: required fields, valid evidence references, policy date boundaries, permitted actions, and review-budget limits. Semantic review checks whether the prose is actually supported; reference presence alone is insufficient.

Return only responses that pass the checks required by their route. The `response` field is reserved for answered results; unresolved results carry clarification questions, an escalation summary, or a technical error instead. They must not expose an unresolved internal draft as approved advice. The prototype proposes responses only; it does not send messages, issue refunds, or change orders.

Track route and reason codes, route transitions, validation failures, revision count, latency, and provider token usage when available. Avoid logging API keys and full customer messages by default.

## 8. Delivered project layout

See [STRUCTURE.md](../../STRUCTURE.md) for module responsibilities and the full artifact map.

```text
docs/
  plan.md
  todo.md
  sample-policies.md
  retrieval.md
  routing.md
  providers.md
  graph.md
  evaluation.md
  demo.md
  STRUCTURE.md
main.py
evaluate.py
smoke_test.py
src/reflection_agent/
  __init__.py
  core/
    __init__.py
    config.py
    models.py
    paths.py
  application/
    __init__.py
    demo.py
    evaluation.py
  rag/
    __init__.py
    retrieval.py
  support/
    __init__.py
    policies.py
    router.py
    validation.py
  workflow/
    __init__.py
    graph.py
    nodes.py
  providers/
    __init__.py
    base.py
    deepseek.py
    prompts.py
examples/
  policies.json
  tracking.json
  routine_return.json
  missing_information.json
  simple_warranty.json
  complex_coverage.json
  protection_standard.json
  delivery_dispute.json
  authority_limit.json
  expected_routes.json
evaluation/
  cases.json
  human-review.json
  inputs/
    travel_coverage.json
    tracking_override.json
reports/
  evaluation.json
  evaluation.md
  live-smoke.json
  verification.md
tests/
  conftest.py
  test_foundation.py
  test_models.py
  test_router.py
  test_policies.py
  test_retrieval.py
  test_validation.py
  test_graph.py
  test_provider.py
  test_evaluation.py
  test_regressions.py
.env.example
.gitignore
pyproject.toml
uv.lock
README.md
```

## 9. Implementation phases

### Phase 1 — Foundation

- Create the uv project, Python package, LangGraph dependency, configuration, and `main.py` entry point.
- Add typed inputs, sample policies, and clearly labeled fictional fixtures.
- Document setup, configuration, and how to run the script offline.

### Phase 2 — Routing and policy logic

- Implement local policy retrieval with applicability checks and evidence references.
- Implement policy calculations, evidence checks, routing reasons, and precedence.
- Implement direct/rules responses, clarification, and human-review results.
- Assemble those paths as LangGraph nodes and conditional edges.
- Let `main.py` call the router directly to inspect fixture routes without an API key; select this behavior with a script variable.

### Phase 3 — Selective reflection

- Add the LangChain `ChatDeepSeek` adapter, prompt templates, and validated request/response contracts.
- Implement evidence-grounded drafting, review, revision, and final validation.
- Support escalation after failed validation and enforce revision/retry budgets.

### Phase 4 — Verification and demonstration

- Test every route and precedence case with deterministic fixtures.
- Test policy retrieval applicability, exceptions, missing evidence, and graph termination.
- Test day 30/31 and day 365/366 boundaries, missing facts, and conflicting evidence.
- Test a missed warranty clause being caught and corrected by a scripted reviewer.
- Test failed review exhaustion, invalid JSON, timeouts, unknown references, and unsupported proposed actions.
- Verify simple routes avoid drafting/review calls; any optional understanding call is counted separately.
- Run Ruff and pytest, then an optional live DeepSeek smoke test when credentials are configured. Report mocked and live verification separately.

## 10. Completion criteria

- All five routes are demonstrated through `main.py` using selectable fixtures, with explicit reasons and no command-line argument parsing.
- Simple cases complete without reflection; qualifying complex cases receive bounded review.
- A failed draft check can trigger reflection even when initial routing selected a simpler path.
- Missing facts cause clarification rather than fabricated data.
- Unresolved evidence, authority limits, exhausted review, and provider failures have explicit outcomes.
- Rejected drafts are not returned as successful customer responses.
- Offline tests pass without credentials, and secrets stay outside tracked files.
- LangGraph runs the workflow, and generated policy claims reference retrieved local policy evidence.
- The README includes setup instructions, `uv run main.py`, how to select example tickets in the script, and clearly identified prototype limitations.

## 11. Evaluation after the prototype

Use a small labeled ticket set to compare the same drafting workflow with and without selective reflection. Assess route accuracy, missed entitlements, unsupported promises, unresolved-case handling, latency, and token usage. Have a person judge answer quality; do not rely solely on the same model grading itself.

Adjust routing triggers from those results. Keep reflection only where it catches enough meaningful errors to justify its additional cost and response time. Production order connectors, semantic retrieval, an API/UI, and persistent audit storage can follow after this behavior is validated.

The detailed implementation checklist and stage exit criteria are in [todo.md](todo.md).

## Runtime provider update — 2026-12-13

The shipped offline provider and mock/live switch have been removed. DeepSeek is the only model implementation; test doubles are isolated under tests. Evaluation now runs actual model operations over 11 cases, with no predetermined reflective outcome and two optional draft comparisons. Saved scripted reports are historical and were not regenerated.
