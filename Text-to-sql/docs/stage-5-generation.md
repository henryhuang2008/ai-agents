# Stage 5 — Structured DeepSeek SQL generation

The online project uses LlamaIndex's explicitly configured OpenAI-compatible chat adapter for DeepSeek. It passed a live authentication and JSON smoke test with `deepseek-flash`. The current configured key is supplied through the environment; `DEEPSEEK_BASE_URL`, `DEEPSEEK_MODEL`, `DEEPSEEK_TIMEOUT_SECONDS`, and `DEEPSEEK_MAX_OUTPUT_TOKENS` are available in `online/.env.example`.

`online/generation/deepseek.py` configures the provider and disables thinking for the initial SQL-generation model. `online/generation/proposal.py` constructs the prompt using the question, live-authorized schema context, approved relationships, and reviewed business guidance. The chat client has no database connection or execution tools.

The strict Pydantic proposal contract in `online/generation/contract.py` defines:

| Field | Purpose |
| --- | --- |
| `status` | `proposal`, `clarification`, or `unsupported` |
| `sql` | A single PostgreSQL read-query proposal |
| `parameters` | Ordered typed values supplied separately from SQL text |
| `referenced_objects` | Unique qualified physical relations from the selected context |
| `assumptions` | Brief business assumptions |
| `message` | Clarification question or unsupported reason for a non-proposal |

Parameters use PostgreSQL positional markers (`$1`, `$2`, and so on) with explicit type casts. Python validates parameter types, ISO dates and timestamps, numeric values, JSON shape, and referenced relation declarations. For example, a month filter is `purchased_at >= $1::date AND purchased_at < $2::date` with two date parameters. The model is instructed to preserve requested result shape, metric grain, and eligible cohorts, and to use only approved relationships. Delivered-only grouped sales queries apply the delivered cohort filter before grouping so months without eligible items are omitted. Independent reporting alternatives can be selected individually without inferring a join.

Invalid structured responses are eligible for bounded repair in the workflow. Requests outside the authorized relation scope produce a denial. The proposal is then independently validated in Stage 6.
