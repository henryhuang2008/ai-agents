"""Verify seeded data, PostgreSQL keyword retrieval, and typed tool results without an LLM."""

import json

from sqlalchemy import func, select

from app.agent.tools.common import ToolContext
from app.agent.tools.deployments import list_deployments
from app.agent.tools.logs import search_logs
from app.agent.tools.metrics import get_service_health
from app.agent.tools.runbooks import search_runbooks
from app.data.contracts import DeploymentQuery, HealthQuery, LogQuery, RunbookQuery, TimeRange
from db.models import ApplicationLog, Dataset, Deployment, MetricSample, Runbook, RunbookChunk
from db.seeding import SCENARIOS, dataset_id
from db.session import SessionLocal


def main() -> None:
    window = TimeRange.model_validate(
        {"start": "2026-12-04T05:55:00Z", "end": "2026-12-04T06:15:00Z"}
    )
    with SessionLocal() as db:
        counts = {
            model.__tablename__: int(db.scalar(select(func.count()).select_from(model)) or 0)
            for model in (Dataset, Deployment, ApplicationLog, MetricSample, Runbook, RunbookChunk)
        }
        assert counts["datasets"] >= 3 and counts["runbooks"] >= 3, "Seed and ingest first"
        for slug in SCENARIOS:
            context = ToolContext(db, dataset_id(slug))
            deployments = list_deployments(
                context,
                DeploymentQuery(
                    service="checkout-api",
                    environment="production",
                    time_range=window,
                ),
            )
            logs = search_logs(
                context,
                LogQuery(
                    service="checkout-api",
                    environment="production",
                    time_range=window,
                ),
            )
            health = get_service_health(
                context,
                HealthQuery(
                    service="checkout-api",
                    environment="production",
                    time_range=window,
                ),
            )
            runbooks = search_runbooks(
                context,
                RunbookQuery(
                    service="checkout-api",
                    query="database",
                    tags=["database"],
                ),
            )
            assert logs.items and health.metrics and runbooks.items, "Missing source evidence"
            assert all(f"dataset:{context.dataset_id}/" in item.evidence_ref for item in logs.items)
            # Validate the complete serialized shape as well as the SQL queries.
            json.dumps(
                [
                    deployments.model_dump(mode="json"),
                    logs.model_dump(mode="json"),
                    health.model_dump(mode="json"),
                    runbooks.model_dump(mode="json"),
                ]
            )
            print(
                json.dumps(
                    {
                        "scenario": slug,
                        "deployments": len(deployments.items),
                        "logs": len(logs.items),
                        "metric_series": len(health.metrics),
                        "runbook_hits": len(runbooks.items),
                        "status": "passed",
                    }
                )
            )
        print(json.dumps({"counts": counts, "status": "passed", "model_calls": 0}))


if __name__ == "__main__":
    main()
