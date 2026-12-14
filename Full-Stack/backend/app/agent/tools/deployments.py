import uuid
from datetime import datetime

from pydantic import JsonValue
from sqlalchemy import select

from app.agent.tools.common import Evidence, ToolContext, ToolResult, aware, source_ref
from app.data.contracts import DeploymentQuery
from db.models import Deployment


class DeploymentEvidence(Evidence):
    id: uuid.UUID
    service: str
    environment: str
    version: str
    previous_version: str
    commit_sha: str
    deployed_at: datetime
    status: str
    deployed_by: str
    change_summary: str
    config_changes: dict[str, JsonValue]


def list_deployments(
    context: ToolContext, query: DeploymentQuery
) -> ToolResult[DeploymentEvidence]:
    rows = list(
        context.db.scalars(
            select(Deployment)
            .where(
                Deployment.dataset_id == context.dataset_id,
                Deployment.service_id == context.service_id(query.service),
                Deployment.environment == query.environment,
                Deployment.deployed_at >= query.time_range.start,
                Deployment.deployed_at < query.time_range.end,
            )
            .order_by(Deployment.deployed_at.desc(), Deployment.source_key)
            .limit(query.limit + 1)
        )
    )
    return ToolResult(
        items=[
            DeploymentEvidence(
                evidence_ref=source_ref(context, "deployment", row.source_key),
                source_type="deployment",
                id=row.id,
                service=query.service,
                environment=row.environment,
                version=row.version,
                previous_version=row.previous_version,
                commit_sha=row.commit_sha,
                deployed_at=aware(row.deployed_at),
                status=row.status,
                deployed_by=row.deployed_by,
                change_summary=row.change_summary,
                config_changes=row.config_changes,
            )
            for row in rows[: query.limit]
        ],
        truncated=len(rows) > query.limit,
    )
