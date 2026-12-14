import json
from datetime import datetime, timedelta

from pydantic import BaseModel
from sqlalchemy import select

from app.agent.tools.common import ToolContext, ToolInputError, aware, source_ref
from app.data.contracts import METRIC_UNITS, HealthQuery, TimeRange
from db.models import MetricSample


class MetricPoint(BaseModel):
    value: float
    window_start: datetime
    window_seconds: int
    evidence_ref: str


class MetricSummary(BaseModel):
    metric_name: str
    unit: str
    labels: dict[str, str]
    sample_count: int
    first: MetricPoint
    latest: MetricPoint
    minimum: MetricPoint
    maximum: MetricPoint


class HealthResult(BaseModel):
    service: str
    environment: str
    time_range: TimeRange
    metrics: list[MetricSummary]
    missing_metrics: list[str]
    coverage_note: str = (
        "Only fully contained observed windows are summarized. Gaps and absent metrics are not "
        "healthy signals. Extrema are per-window observations; no overall p95 or aggregate error "
        "ratio is computed. Different label sets remain separate."
    )


def get_service_health(context: ToolContext, query: HealthQuery) -> HealthResult:
    names: list[str] = list(query.metric_names) or list(METRIC_UNITS)
    rows = list(
        context.db.scalars(
            select(MetricSample)
            .where(
                MetricSample.dataset_id == context.dataset_id,
                MetricSample.service_id == context.service_id(query.service),
                MetricSample.environment == query.environment,
                MetricSample.metric_name.in_(names),
                MetricSample.window_start >= query.time_range.start,
                MetricSample.window_start < query.time_range.end,
            )
            .order_by(MetricSample.window_start, MetricSample.source_key)
            .limit(5001)
        )
    )
    if len(rows) > 5000:
        raise ToolInputError("Too many metric samples; narrow the time range or metric names")
    groups: dict[tuple[str, str], list[MetricSample]] = {}
    for row in rows:
        if aware(row.window_start) + timedelta(seconds=row.window_seconds) > query.time_range.end:
            continue
        if METRIC_UNITS.get(row.metric_name) != row.unit:
            raise ToolInputError("Stored metric unit is inconsistent; check the source data")
        key = (row.metric_name, json.dumps(row.labels, sort_keys=True))
        groups.setdefault(key, []).append(row)
    if len(groups) > 32:
        raise ToolInputError("Too many metric series; narrow the requested metrics or time range")

    def point(row: MetricSample) -> MetricPoint:
        return MetricPoint(
            value=row.value,
            window_start=aware(row.window_start),
            window_seconds=row.window_seconds,
            evidence_ref=source_ref(context, "metric", row.source_key),
        )

    summaries = [
        MetricSummary(
            metric_name=name,
            unit=values[0].unit,
            labels=values[0].labels,
            sample_count=len(values),
            first=point(values[0]),
            latest=point(values[-1]),
            minimum=point(min(values, key=lambda sample: sample.value)),
            maximum=point(max(values, key=lambda sample: sample.value)),
        )
        for (name, _), values in sorted(groups.items())
    ]
    found = {summary.metric_name for summary in summaries}
    return HealthResult(
        service=query.service,
        environment=query.environment,
        time_range=query.time_range,
        metrics=summaries,
        missing_metrics=sorted(set(names) - found),
    )
