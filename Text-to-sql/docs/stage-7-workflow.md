# Stage 7 — Standalone online workflow and bounded recovery

Run the complete workflow from `online/` using the existing Python environment.

```powershell
python main.py
```

Edit the defaults at the top of `online/main.py` to change the question, profile, catalog freshness interval, result limits, SQL display, or repair limits. `online/workflow/query.py` connects grounding, DeepSeek proposal generation, independent validation, and restricted PostgreSQL execution.

The workflow refreshes current authorization immediately before generation, validates all proposals, and rechecks the actual schema and grants in the execution session. The default request budget is 30 seconds, seven total provider attempts, and one repair attempt, with an enforced maximum of two repairs. Transport retries inside the workflow are disabled. Malformed model responses, correctable database reference errors, and deterministically identified eligible-cohort errors can trigger regeneration. An unsupported proposal from an otherwise successful grounding can trigger a bounded expansion to additional initially authorized context. Expanded context is intersected with current grants and does not authorize speculative joins. Authorization and SQL-policy denials stop recovery.

If clarification is required, the terminal entry point can prompt for an answer once and submit the clarified question through the same workflow. Empty results are returned as success. The output includes an optional generated SQL string, assumptions, bounded rows, truncation, and an explanation derived from the actual rows. Explanations are deterministic in the local script, avoiding an additional provider request.

`online/reports/query-audit.jsonl` holds redacted records with request IDs, selected approved objects, active/source catalog versions, provider model, validation/execution phases, token usage, result count, elapsed time, and repair count. Questions, SQL, bound parameters, result values, and credentials are excluded.

The end-to-end local run was verified using both providers and the actual PostgreSQL analyst credentials. The default monthly item-sales question returned eight eligible purchase months in 2018, matching the Stage 1 reference results. Mocked workflow tests cover invalid responses, bounded repair, eligible-cohort repair, budget exhaustion, unauthorized proposals, clarification, provider failure, and successful empty results.
