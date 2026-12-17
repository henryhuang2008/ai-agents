# Proposed Architecture

Updated: 2026-12-17. Status: partially implemented. The supervisor, specialist agents, scoped tools, structured findings/proposals, and deterministic policy evaluation exist. Persistent Human-in-the-Loop remains pending.

## Entry point and model integration

The application starts from a plain `main.py` script, creates a trusted synthetic case, and calls `application.run_case()`. That function runs the supervisor and evaluates the resulting proposal against deterministic policy. Startup requires a DeepSeek key. Python 3.12 and dependencies are managed with uv. No CLI framework is used.

Agents use the shared model factory built with `ChatDeepSeek` from `langchain-deepseek`. Model alias, credentials, timeouts, budgets, and retries are loaded from settings. Structured output uses LangChain `ToolStrategy` alongside business tools. Integration diagnostics remain separately available through `scripts/live_smoke.py`; see [integration evidence](INTEGRATION.md).

## Proposed execution

```text
main.py -> application functions -> LangGraph case workflow
                                      |
                                      +-- Main supervisor
                                      |     +-- Support specialist tool
                                      |     +-- Logistics specialist tool
                                      |     +-- Payments specialist tool
                                      |
                                      +-- Deterministic policy
                                      +-- Human review when required
                                      +-- Authorized simulated action
                                      +-- Final outcome and receipt
```

The supervisor calls `ask_support`, `ask_logistics`, and `ask_payments` tools, which invoke the shared specialist function with the corresponding role. LangChain specialists receive scoped tasks and authorized records, use narrowly defined business tools, and return validated findings with evidence references. A per-specialist evidence catalog rejects references to records that were not retrieved. Completed results are reused within one case. Specialist sessions run sequentially even when a model emits several delegation calls.

Middleware enforces per-agent and case-wide model-call budgets, accounts for supported retries, and caps request timeouts at the remaining case deadline. The current `run_case()` returns findings, a proposal, policy decision, and case state without executing a remedy.

## State and Human-in-the-Loop

LangGraph will persist case state and pause before review-required execution. A trusted caller will approve, reject, or supply missing information through Python application functions. Approval will apply only to the stored proposal version. Changed proposals require a new decision.

Checkpoints will support restart recovery. A separate transactional action ledger will prevent duplicate simulated remedies; checkpointing alone is insufficient to guarantee that behavior. Application code will enforce customer access, policy, budgets, and execution authorization.

## Domain and extension boundary

The proposed first domain is missing retail deliveries, using synthetic order, carrier, inventory, and payment records. Domain adapters and policies will remain separate from agent orchestration. A later logistics supervisor with workers is optional and will require an evaluated benefit.

The scope and acceptance criteria live in [PLAN.md](PLAN.md). Stage tasks and verified completion are tracked in [TODO.md](TODO.md). The full case workflow shown above is still pending.

