# Stage 4 SQL generation and clarification

Stage 4 uses DeepSeek to turn authorized Olist catalog context into typed PostgreSQL proposals. The caller can receive a proposal, a clarification question, an unsupported outcome, or a generation failure. The command reads catalog metadata and submits chat requests. Query execution belongs to Stage 5.

## Generate a proposal

Run from the project root with the local PostgreSQL database, the published [Stage 2 catalog](stage-2-catalog.md), and the DeepSeek key in `.env`.

```powershell
uv sync --locked
uv run --locked python -m text_to_sql.generation --profile sales --catalog-only --question "Show delivered item sales by purchase month from January 1 through June 30, 2018."
```

The explicit `--catalog-only` option uses the current approved views for the selected profile. It allows generation while Bailian workspace configuration is pending. Omit the option after preparing the profile's [Stage 3 retrieval index](stage-3-grounding.md) to use LlamaIndex grounding. The selected context is checked against current PostgreSQL grants in either mode.

The `--profile` argument is for a trusted local operator. An application must derive that profile from the authenticated user.

## Proposal contract

| Field | Meaning |
| --- | --- |
| `status` | `proposal`, `clarification`, `unsupported`, or `failure` |
| `sql` | One proposed PostgreSQL query with positional placeholders such as `$1::date` |
| `parameters` | Ordered typed values kept separately from SQL. The first entry binds to `$1`. |
| `referenced_objects` | The approved schema-qualified relations used by the statement |
| `assumptions` | Brief assumptions drawn from the authorized reporting context |
| `message` | A clarification, unsupported explanation, or sanitized error for outcomes without SQL |
| `trace` | Model ID, catalog version, context fingerprint, selected object identifiers, mode, and outcome |

The generation contract checks JSON shape, parameter types and positions, the PostgreSQL statement, and agreement between declared and parsed relations. The prompt includes approved joins, table grain, metric definitions, and source date coverage when available. Stage 5 adds the independent execution policy, checks current permissions, and binds parameters through the database driver.

The SQLGlot dependency uses a package-specific PyPI mirror because the primary file endpoint failed during installation. Its locked wheel SHA-256 matches the official PyPI release.

Clarification and unsupported rules can stop a request before calling DeepSeek. Supply the requested detail in a new question to continue.

Use `--audit-log reports/stage4-proposals.jsonl` to append the trace to a local file. The trace excludes question text, generated SQL, bound values, credentials, and provider response bodies.

## Verification commands

```powershell
uv run --locked python -m unittest discover -s tests/integration -p test_stage4_generation.py -v
$env:OLIST_STAGE4_LIVE = '1'
uv run --locked python -m unittest discover -s tests/integration -p test_stage4_generation.py -v
```

The local checks use simulated chat responses to exercise contract failures, an approved multi-relation join, and early outcomes. The opt-in live checks use the historical Olist catalog for date filtering, sales aggregation, yearly repeat customers, the seller-level delivery grain, and refusal of an unsupported order-level join.

The combined PostgreSQL and live DeepSeek suite passed 13 checks. In the seller case, the model bound the 50-order minimum separately and counted eligible delivery records at the seller-order grain. The CLI also wrote a redacted JSONL trace. Live Bailian-backed retrieval remains pending the workspace API base URL.
