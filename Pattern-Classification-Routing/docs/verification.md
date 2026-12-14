# Verification — 2026-12-13

This record applies to the simplified LangChain LLM implementation with provider-neutral application names.

| Check | Observed result |
| --- | --- |
| `uv run --offline pytest -q --tb=short` | 81 passed |
| `uv run --offline ruff check .` | Passed |
| `uv run --offline ruff format --check .` | Passed |
| `uv run --offline pyright` | 0 errors, 0 warnings |
| `uv lock --check --offline` | Passed; 51 resolved packages |
| Actual `main.py --help` subprocess | Passed without credentials or model calls |
| Live `scripts/smoke.py` before the naming update | Passed; three agents, three respective tools, seven model calls |

Offline tests verify multi-intent extraction contracts, repeated intents, strict safety fields,
invalid/duplicate JSON, all conditional routes, tool input validation, fixed order scope,
isolated fixture copies, tool-message handling, tool allowlists, missing records, turn/output limits,
whole-list validation, policy and clarification short circuits, partial failures, credential
handling, sanitized provider errors, actual script wiring, JSON output, and exit codes.

The live request asked for order `ORD-1001`, product `PROD-001`, and the return policy.
The resulting agents were `order_agent`, `product_agent`, and `support_agent`; their tools were
`get_order`, `get_product`, and `get_support_policy`. The observed seven calls were one
classifier call plus two model turns per agent. No separate guardrail call was made.
[Live smoke metadata](live-smoke.json) contains no key or raw provider output.

Runtime: Python 3.12; locked `langchain-deepseek` 1.2.1 and `langchain-core` 1.9.4.
The dependency lock and active source contain no LiteLLM or LangGraph dependency/import.
The previous virtual environment had stale launcher paths after the project folder rename;
pytest and Pyright launchers were reinstalled through uv and the normal commands now pass.

The provider-neutral naming update was verified offline, including injected chat models,
legacy environment compatibility, and canonical `LLM_*` setting precedence. The live smoke
above was recorded before this naming update and was not repeated for the rename.

This is a synthetic regression demonstration. The live smoke is not a classifier accuracy,
policy-safety, or generated-answer-quality benchmark. Previous LiteLLM evaluation artifacts
were archived with the earlier implementation and do not measure this version.

