from datetime import datetime

from pydantic import JsonValue
from sqlalchemy import or_, select

from app.agent.tools.common import Evidence, ToolContext, ToolResult, aware, source_ref
from app.data.contracts import LogQuery
from db.models import ApplicationLog, Deployment


class LogEvidence(Evidence):
    service: str
    environment: str
    occurred_at: datetime
    level: str
    message: str
    error_code: str | None
    request_id: str | None
    trace_id: str | None
    deployment_ref: str | None
    attributes: dict[str, JsonValue]


def search_logs(context: ToolContext, query: LogQuery) -> ToolResult[LogEvidence]:
    statement = (
        select(ApplicationLog, Deployment.source_key)
        .outerjoin(Deployment, ApplicationLog.deployment_id == Deployment.id)
        .where(
            ApplicationLog.dataset_id == context.dataset_id,
            ApplicationLog.service_id == context.service_id(query.service),
            ApplicationLog.environment == query.environment,
            ApplicationLog.occurred_at >= query.time_range.start,
            ApplicationLog.occurred_at < query.time_range.end,
        )
    )
    if query.level:
        statement = statement.where(ApplicationLog.level == query.level)
    if query.query:
        statement = statement.where(
            or_(
                ApplicationLog.message.icontains(query.query, autoescape=True),
                ApplicationLog.error_code.icontains(query.query, autoescape=True),
                ApplicationLog.request_id.icontains(query.query, autoescape=True),
                ApplicationLog.trace_id.icontains(query.query, autoescape=True),
            )
        )
    rows = list(
        context.db.execute(
            statement.order_by(ApplicationLog.occurred_at.desc(), ApplicationLog.source_key).limit(
                query.limit + 1
            )
        )
    )
    return ToolResult(
        items=[
            LogEvidence(
                evidence_ref=source_ref(context, "log", log.source_key),
                source_type="log",
                service=query.service,
                environment=log.environment,
                occurred_at=aware(log.occurred_at),
                level=log.level,
                message=log.message,
                error_code=log.error_code,
                request_id=log.request_id,
                trace_id=log.trace_id,
                deployment_ref=source_ref(context, "deployment", deployment_key)
                if deployment_key
                else None,
                attributes=log.attributes,
            )
            for log, deployment_key in rows[: query.limit]
        ],
        truncated=len(rows) > query.limit,
    )
