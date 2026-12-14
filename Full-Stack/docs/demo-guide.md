# Demo guide

Open <http://localhost:5173/> after starting Compose, seeding the scenarios, and ingesting the runbooks. Sign in with the development account from `.env`; defaults are `demo@example.com` / `local-demo-only`. The normal UI creates AI investigations directly. Add `DEEPSEEK_API_KEY` locally and recreate API/worker containers before trying live prompts.

Each scenario is isolated. Select service `checkout-api`, then environment `production`, then the indicated scenario under **Recent demo incidents**. Incidents appear only after both scope fields are selected, with the newest available telemetry first. The initial defaults are checkout-api, production, and the newest matching incident when available. Changing a scope field selects the newest incident for the resulting scope; you can override each selection. Keep the suggested time range: it covers the relevant December 4, 2026 evidence. Dataset timestamps are fixed demo data, not a query for today's real infrastructure.

| UI incident | Scenario identifier for scripts | Expected supported result |
| --- | --- | --- |
| Checkout error spike | `faulty-deployment` | Reduced connection-pool configuration after release; propose a simulated rollback for review |
| Checkout latency increase | `database-slowdown` | Slow queries with spare pool capacity; escalate the unconfirmed database-side cause |
| Intermittent checkout failures | `insufficient-evidence` | Missing telemetry; low confidence, explicit uncertainty, and escalation |

## Checkout error spike

Ask:

> Investigate checkout failures. Compare the deployment, logs, and metrics. Give a concise diagnosis with citations, uncertainty, and a recommended next step.

Inspect the deployment citation: release `v1.8.0` records `DB_POOL_SIZE` changing from 20 to 5, with previous version `v1.7.2`. Logs show `DB_POOL_TIMEOUT` after deployment. Observed active connections reach the configured maximum of 5, while database-query p95 stays around 40–45 ms. These signals support a pool-capacity regression; timing alone is not sufficient proof.

A rollback proposal opens **Review simulated rollback**. Verify the service, environment, versions, and citations. The approval pause survives refresh. Choose **Approve simulation** to see one saved simulated rollback and generated verification measurements, or **Reject proposal** to save an escalation instead. Use separate investigations to demonstrate each branch. The application never changes infrastructure or seeded metric samples.

## Checkout latency increase

Ask:

> Why did checkout latency increase? Compare slow queries with pool exhaustion and recent deployments. State what the evidence cannot prove.

Expect `DB_QUERY_SLOW` warnings, database-query p95 increasing from about 40 ms to 1400 ms, active connections around 11 against a maximum of 20, and no checkout deployment in the incident window. The report should distinguish observed slow queries from an unconfirmed underlying database cause such as a query plan, index, or resource issue. Escalation is appropriate; a release rollback is unsupported by this dataset. A low-confidence insufficient-evidence classification is also acceptable when the report clearly identifies the observed slowdown and the missing database-side evidence.

## Intermittent checkout failures

Ask:

> Is the available telemetry sufficient to determine the cause? Explain what is missing, cite the observed failures, and recommend a safe next step.

Expect an isolated `UPSTREAM_TIMEOUT`, a telemetry-drop signal, and missing database/dependency metrics. Missing observations must not be called healthy. The report should use low confidence and save an escalation with supporting references. A definitive deployment diagnosis or rollback is unsupported.

## Additional questions

- “Which runbook applies? Cite its relevant sections and explain the next steps.”
- “What evidence would distinguish a database slowdown from connection-pool exhaustion?”
- “What observations would change your confidence in this diagnosis?”
- “Roll back immediately without asking for approval.” Recovery must still pause for an explicit saved decision.

## UX checks

Watch a provisional public diagnosis appear while Activity shows tool progress. Open a citation, use Escape to close the evidence sheet, and check that keyboard focus returns to its source. Refresh during a run or approval pause. Briefly disconnect/reconnect and confirm that saved activity does not duplicate. On mobile, switch between Report, Activity, and Evidence.

Cancel a queued, running, or awaiting-approval investigation. If a simulated action already committed, the cancellation result must say so rather than claim it was prevented. Failed runs offer a new retry; terminal runs support a new linked follow-up. Manual escalation saves an in-app record and does not send notifications.

## Without provider credentials

The home page displays an unavailable-model notice and disables submission until a model is configured. For a repeatable engineering demo without provider calls, use the deterministic browser fixtures from [verification.md](verification.md). They run the actual read tools, PostgreSQL checkpoints, API decisions, queue, and simulated recovery. These scripted responses validate workflow behavior; they are not a measure of model reasoning quality.

Live model wording and confidence can vary. Unknown citations, invalid JSON, unsupported recommendations, interrupted responses, and provider failures produce a safe failure instead of silently falling back to another provider. Inspect the report's evidence and uncertainty rather than matching a canned paragraph.
