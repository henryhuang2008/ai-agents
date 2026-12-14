"""Validated source and query contracts shared by scripts and read-only tools."""

import json
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    field_validator,
    model_validator,
)

Slug = Annotated[str, Field(pattern=r"^[a-z][a-z0-9-]{1,63}$")]
SourceKey = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9-]{0,99}$")]
Environment = Literal["production", "staging"]
MetricName = Literal[
    "http_error_ratio",
    "http_request_duration_p95",
    "http_request_rate",
    "db_connections_active",
    "db_connections_max",
    "db_query_duration_p95",
]
Unit = Literal["ratio", "ms", "count", "requests/second"]
METRIC_UNITS: dict[str, Unit] = {
    "http_error_ratio": "ratio",
    "http_request_duration_p95": "ms",
    "http_request_rate": "requests/second",
    "db_connections_active": "count",
    "db_connections_max": "count",
    "db_query_duration_p95": "ms",
}


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False)


class TimeRange(Contract):
    start: AwareDatetime
    end: AwareDatetime

    @field_validator("start", "end")
    @classmethod
    def normalize(cls, value: datetime) -> datetime:
        return value.astimezone(UTC)

    @model_validator(mode="after")
    def check_window(self) -> "TimeRange":
        if not timedelta(0) < self.end - self.start <= timedelta(hours=24):
            raise ValueError("Time range must be positive and at most 24 hours; end is exclusive")
        return self


class ServiceSeed(Contract):
    name: Slug
    description: str = Field(min_length=1, max_length=1000)
    owner_team: str = Field(min_length=1, max_length=100)


class SourceRecord(Contract):
    key: SourceKey
    service: Slug
    environment: Environment = "production"


def bounded_json(value: dict[str, JsonValue]) -> dict[str, JsonValue]:
    if len(json.dumps(value, allow_nan=False)) > 4000:
        raise ValueError("JSON attributes must not exceed 4000 characters")
    return value


class DeploymentSeed(SourceRecord):
    version: str = Field(min_length=1, max_length=100)
    previous_version: str = Field(min_length=1, max_length=100)
    commit_sha: str = Field(pattern=r"^[0-9a-f]{7,64}$")
    deployed_at: AwareDatetime
    status: Literal["succeeded", "failed", "rolled_back"] = "succeeded"
    deployed_by: str = Field(min_length=1, max_length=100)
    change_summary: str = Field(min_length=1, max_length=2000)
    config_changes: dict[str, JsonValue] = Field(default_factory=dict)
    _bounded_config = field_validator("config_changes")(bounded_json)


class LogSeed(SourceRecord):
    occurred_at: AwareDatetime
    level: Literal["DEBUG", "INFO", "WARN", "ERROR"]
    message: str = Field(min_length=1, max_length=2000)
    error_code: str | None = Field(default=None, max_length=100)
    request_id: str | None = Field(default=None, max_length=100)
    trace_id: str | None = Field(default=None, max_length=100)
    deployment_key: SourceKey | None = None
    attributes: dict[str, JsonValue] = Field(default_factory=dict)
    _bounded_attributes = field_validator("attributes")(bounded_json)


class MetricSeed(SourceRecord):
    window_start: AwareDatetime
    window_seconds: int = Field(default=60, ge=1, le=3600)
    metric_name: MetricName
    value: float = Field(ge=0, le=1e12)
    unit: Unit
    labels: dict[str, str] = Field(default_factory=dict, max_length=8)

    @model_validator(mode="after")
    def metric_contract(self) -> "MetricSeed":
        if self.unit != METRIC_UNITS[self.metric_name]:
            raise ValueError("Metric unit does not match its registered definition")
        if self.unit == "ratio" and self.value > 1:
            raise ValueError("Ratios must be fractions between zero and one")
        if self.unit == "count" and not self.value.is_integer():
            raise ValueError("Counts must be integers")
        if any(len(k) > 64 or len(v) > 100 for k, v in self.labels.items()):
            raise ValueError("Metric labels are too long")
        return self


class Scenario(Contract):
    schema_version: Literal[1]
    slug: Slug
    title: str = Field(min_length=1, max_length=200)
    time_range: TimeRange
    services: list[ServiceSeed] = Field(min_length=1, max_length=20)
    deployments: list[DeploymentSeed] = Field(max_length=100)
    logs: list[LogSeed] = Field(max_length=2000)
    metrics: list[MetricSeed] = Field(max_length=5000)

    @model_validator(mode="after")
    def references(self) -> "Scenario":
        services = {s.name for s in self.services}
        if len(services) != len(self.services):
            raise ValueError("Duplicate service name")
        deployments = {d.key: d for d in self.deployments}
        for records in (self.deployments, self.logs, self.metrics):
            if len({r.key for r in records}) != len(records):
                raise ValueError("Duplicate source key within a record type")
            if any(r.service not in services for r in records):
                raise ValueError("Record refers to an undeclared service")
        for entry in self.logs:
            if entry.deployment_key:
                deployment = deployments.get(entry.deployment_key)
                if not deployment or (entry.service, entry.environment) != (
                    deployment.service,
                    deployment.environment,
                ):
                    raise ValueError(
                        "Log deployment reference must match its service and environment"
                    )
                if entry.occurred_at < deployment.deployed_at:
                    raise ValueError("Log cannot precede its associated deployment")
        for at in [d.deployed_at for d in self.deployments] + [
            entry.occurred_at for entry in self.logs
        ]:
            if not self.time_range.start <= at < self.time_range.end:
                raise ValueError("Record timestamp is outside the dataset window")
        identities = set()
        for sample in self.metrics:
            if not (
                self.time_range.start <= sample.window_start
                and sample.window_start + timedelta(seconds=sample.window_seconds)
                <= self.time_range.end
            ):
                raise ValueError("Metric measurement window is outside the dataset window")
            identity = (
                sample.service,
                sample.environment,
                sample.metric_name,
                sample.window_start,
                tuple(sorted(sample.labels.items())),
            )
            if identity in identities:
                raise ValueError("Duplicate metric series/window")
            identities.add(identity)
        return self


class OperationalQuery(Contract):
    service: Slug
    environment: Environment
    time_range: TimeRange


class DeploymentQuery(OperationalQuery):
    limit: int = Field(default=20, ge=1, le=50)


class LogQuery(OperationalQuery):
    query: str = Field(default="", max_length=200)
    level: Literal["DEBUG", "INFO", "WARN", "ERROR"] | None = None
    limit: int = Field(default=20, ge=1, le=50)


class HealthQuery(OperationalQuery):
    metric_names: list[MetricName] = Field(default_factory=list, max_length=6)


class RunbookQuery(Contract):
    query: str = Field(min_length=2, max_length=200)
    service: Slug
    tags: list[Slug] = Field(default_factory=list, max_length=10)
    limit: int = Field(default=5, ge=1, le=10)
