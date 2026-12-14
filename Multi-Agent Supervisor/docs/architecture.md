# Proposed Architecture

Updated: 2026-12-12. Status: planning only; the previous implementation was deleted. Only documentation currently exists.

## Entry point and model integration

The future application will start from a plain `main.py` script calling reusable application functions. Python 3.12 and dependencies will be managed with uv. No CLI framework is planned.

Every agent will use a shared model factory built with `ChatDeepSeek` from `langchain-deepseek`. Model alias, credentials, timeout, and retries will be settings. Actual provider capability verification is pending implementation authorization.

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

LangChain specialists will receive scoped tasks and authorized records, use narrowly defined business tools, and return validated findings with evidence references. The supervisor will coordinate and propose outcomes. Simple lookups will remain ordinary tools.

## State and Human-in-the-Loop

LangGraph will persist case state and pause before review-required execution. A trusted caller will approve, reject, or supply missing information through Python application functions. Approval will apply only to the stored proposal version. Changed proposals require a new decision.

Checkpoints will support restart recovery. A separate transactional action ledger will prevent duplicate simulated remedies; checkpointing alone is insufficient to guarantee that behavior. Application code will enforce customer access, policy, budgets, and execution authorization.

## Domain and extension boundary

The proposed first domain is missing retail deliveries, using synthetic order, carrier, inventory, and payment records. Domain adapters and policies will remain separate from agent orchestration. A later logistics supervisor with workers is optional and will require an evaluated benefit.

The scope and acceptance criteria live in [PLAN.md](PLAN.md). Stage tasks and implementation authorization are tracked in [TODO.md](TODO.md). None of the components described here have been recreated.

