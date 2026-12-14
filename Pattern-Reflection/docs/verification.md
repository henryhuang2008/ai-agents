# Verification — simplified tool-based workflow

Verified on 2026-12-13. This record applies to the compact implementation, rather
than the previous RAG/example-file workflow.

## Local checks

- `uv run --locked --offline pytest -q`: **60 passed**. Network access is blocked
  and real credentials are removed by the unit-test fixture.
- `uv run --locked --offline ruff check .`: passed.
- `uv run --locked --offline ruff format --check .`: passed.
- `uv run --locked --offline pyright`: zero errors and warnings.
- Every active package module imports successfully. Retired runtime directories,
  entry points and imports are absent.

The tests exercise known/unknown orders, copied read-only outputs, missing facts,
inclusive 30/365/730-day boundaries, five routes, authority precedence, conflicting
claims, simple paths skipping reflection, content failures entering reflection,
unsupported promises, missing/ineligible/duplicate options, successful revision,
0/1/2 revision limits, final-draft review, one preserved snapshot, state reset,
malformed model output, tool failures and sanitized model/configuration failures.
Test LLM doubles live only in tests; business data uses the actual mock tools.

## Real DeepSeek check

`main.py` was executed as a separate process with the configured `deepseek-chat`
model and the built-in ORD1002 question. The final check used a 30-second timeout
per call, no SDK retries, a 2,048-token output limit and one permitted revision:

| Observation | Result |
| --- | --- |
| Script exit code | 0 |
| Final status / route | answered / reflect |
| Tools | get_order, check_support_options |
| Revisions / reviews | 0 / 1 |
| Elapsed time | 5.40 seconds |

Earlier live checks escalated after review exhaustion because the model included
an ineligible return in `covered_options`. Deterministic validation withheld those
answers even when the semantic reviewer passed them. Prompts and revision feedback
now specify exactly the option kinds marked `eligible=true`. Regression tests cover
missing, extra ineligible and duplicate options.

The final answer explained that returns were unavailable, both assessments were
eligible, and the tools supplied no basis for ranking timing, cost or priority.
It made no service-date commitment and performed no external action. A later prompt
wording adjustment requests plain option names in answer prose.

[The sanitized record](live-smoke.json) preserves the initial and corrected smoke
outcomes and the diagnostic summary. Historical results are under
[archive/v1](archive/v1/README.md). No human quality assessment or production
accuracy claim is inferred from these checks.

## Package organization verification

After moving the same six implementation modules into `core/`, `integrations/`
and `workflow/`, all **60 tests passed** again, with Ruff, formatting and Pyright
also passing. Imports and test patch targets use the new paths; no flat-module
compatibility wrappers remain. Every package module and the `main.py` entry
imports successfully without invoking DeepSeek.

The README, plan, structure guide, checklist and scoped structure reference in the
parent `AGENTS.md` match the delivered layout. The earlier live smoke record is
retained as integration history; this import-only reorganization did not perform
additional paid API calls.
