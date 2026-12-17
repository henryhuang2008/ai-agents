from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TaxiTrip(StrictModel):
    trip_id: str
    base_fare_cents: int = Field(ge=0)
    surcharges_cents: int = Field(ge=0)
    tip_cents: int = Field(ge=0)
    tolls_cents: int = Field(ge=0)
    recorded_total_cents: int = Field(ge=0)


class TaxiFixture(StrictModel):
    case: Literal["taxi"]
    version: str
    seed: int
    trips: list[TaxiTrip] = Field(min_length=1)


class ClosureNotice(StrictModel):
    notice_id: str
    segment_id: str
    start: str
    end: str
    reason: str


class RouteSegment(StrictModel):
    segment_id: str
    time: str


class RouteTransfer(StrictModel):
    station: str
    minutes: int = Field(ge=0)


class SubwayRoute(StrictModel):
    route_id: str
    stations: list[str] = Field(min_length=2)
    segments: list[RouteSegment]
    transfers: list[RouteTransfer] = Field(default_factory=list)
    departure_time: str
    arrival_time: str
    evidence_ids: list[str]


class SubwayFixture(StrictModel):
    case: Literal["subway"]
    version: str
    timezone: str
    origin: str
    destination: str
    departure_time: str
    minimum_transfer_minutes: int = Field(ge=0)
    closure: ClosureNotice
    routes: list[SubwayRoute] = Field(min_length=1)


class FlightCount(StrictModel):
    record_id: str
    date: str
    airport: str
    carrier: str
    scheduled: int = Field(ge=0)
    cancelled: int = Field(ge=0)

    @model_validator(mode="after")
    def cancellations_within_scheduled(self):
        if self.cancelled > self.scheduled:
            raise ValueError("cancelled flights cannot exceed scheduled flights")
        return self


class AirlineNotice(StrictModel):
    notice_id: str
    date: str
    airport: str
    carrier: str
    text: str
    classification: Literal["documented_finding", "attributed_explanation", "unresolved"]


class AirlineFixture(StrictModel):
    case: Literal["airline"]
    version: str
    focal_carrier: str
    carrier_groups: dict[str, list[str]]
    flight_counts: list[FlightCount] = Field(min_length=1)
    notices: list[AirlineNotice] = Field(min_length=1)


class SubwayLookupArgs(StrictModel):
    lookup_kind: Literal["service_notice", "timetable", "stop"] = "timetable"
    max_routes: int = Field(ge=1, le=4)
    include_notice: bool


class TaxiArithmeticPlan(StrictModel):
    operations: list[Literal["sum_components", "recorded_minus_sum"]] = Field(min_length=2, max_length=2)


class TaxiMismatch(StrictModel):
    trip_id: str
    difference_cents: int


class TaxiAnswer(StrictModel):
    match_count: int | None
    mismatches: list[TaxiMismatch] = Field(default_factory=list)
    count_disagreement: bool | None = None
    row_disagreement: bool | None = None


class SubwayAnswer(StrictModel):
    route_id: str | None
    arrival_time: str | None
    closure_explanation: str
    evidence_ids: list[str] = Field(default_factory=list)


class AirlineCounts(StrictModel):
    scheduled: int = Field(ge=0)
    cancelled: int = Field(ge=0)


class AirlineDayAnswer(StrictModel):
    date: str
    shared_airports: list[str]
    excluded_airports: list[str]
    focal_counts: AirlineCounts
    comparison_counts: AirlineCounts
    focal_rate_pct: float
    weighted_comparison_rate_pct: float
    gap_percentage_points: float


class AirlineClaim(StrictModel):
    claim: str
    evidence_ids: list[str] = Field(default_factory=list)
    label: Literal["documented_finding", "attributed_explanation", "unresolved"]


class AirlineAnswer(StrictModel):
    days: list[AirlineDayAnswer]
    largest_absolute_gap_days: list[str]
    claims: list[AirlineClaim] = Field(default_factory=list)


class ModelConfig(StrictModel):
    provider: str = "deepseek"
    model: str
    temperature: float = 0.0
    max_tokens: int = 1800


class RunRecord(StrictModel):
    run_id: str
    case_id: str
    fixture_version: str
    method_id: str
    model_configuration: ModelConfig
    prompt_version: str = "v1"
    final_answer: dict[str, Any] | None = None
    calculations: dict[str, Any] = Field(default_factory=dict)
    tool_results: list[dict[str, Any]] = Field(default_factory=list)
    intermediate_artifacts: list[dict[str, Any]] = Field(default_factory=list)
    status: Literal["success", "failed", "abstained", "limit_reached", "pending"]
    error: str | None = None
    model_calls: int = 0
    tool_calls: int = 0
    token_usage: dict[str, int] = Field(default_factory=dict)
    limits: dict[str, int] = Field(default_factory=dict)
    tool_permissions: list[str] = Field(default_factory=list)
    elapsed_seconds: float = 0.0


class CaseAnswer(StrictModel):
    answer: dict[str, Any]
    plan: str = ""
    claims: list[dict[str, Any]] = Field(default_factory=list)
    confidence: str = "unknown"
