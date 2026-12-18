from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..cases import airline, subway, taxi
from ..models import (
    AirlineFixture,
    SubwayFixture,
    TaxiFixture,
)
from ..infrastructure.paths import PROJECT_ROOT


CASE_MODULES = {"taxi": taxi, "subway": subway, "airline": airline}
FIXTURE_MODELS = {
    "taxi": TaxiFixture,
    "subway": SubwayFixture,
    "airline": AirlineFixture,
}
CASE_QUESTIONS = {
    "taxi": "For 100 synthetic trips, how many recorded totals match the sum of components and which differ?",
    "subway": "What is the earliest valid arrival during the simulated closure?",
    "airline": "On which day did the focal cancellation rate diverge most, using shared-airport weighted comparison?",
}


def paths(case_id: str, fixture_id: str) -> tuple[Path, Path]:
    return (
        PROJECT_ROOT / "mock_data" / case_id / f"{fixture_id}.json",
        PROJECT_ROOT / "generated_outputs" / "references" / case_id / f"{fixture_id}.json",
    )


def load_fixture(case_id: str, fixture_id: str) -> Any:
    fixture_path, _ = paths(case_id, fixture_id)
    return FIXTURE_MODELS[case_id].model_validate_json(
        fixture_path.read_text(encoding="utf-8")
    )


def input_data(case_id: str, fixture: Any) -> dict[str, Any]:
    return fixture.model_dump(mode="json")


def prompt_context(case_id: str) -> str:
    if case_id == "taxi":
        return (
            f"{CASE_QUESTIONS[case_id]} Compute component sum; signed difference is "
            "recorded_total_cents minus sum. Return match_count and all mismatches "
            "as {trip_id, difference_cents}."
        )
    if case_id == "subway":
        return (
            f"{CASE_QUESTIONS[case_id]} Return route_id, arrival_time, "
            "closure_explanation and evidence_ids; do not use a segment during the closure."
        )
    return (
        f"{CASE_QUESTIONS[case_id]} Return daily counts, rates, shared/excluded coverage, "
        "largest absolute gap day(s), and claims with evidence IDs and labels. Compare cancellation "
        "rates over shared airports only; weight comparison rates by focal scheduled departures."
    )


def taxi_executor(data: dict[str, Any], plan: Any) -> dict[str, Any]:
    fixture = TaxiFixture.model_validate(data)
    return taxi.reference(fixture)


def build_reference(case_id: str, fixture_id: str) -> Path:
    fixture = load_fixture(case_id, fixture_id)
    result = CASE_MODULES[case_id].reference(fixture)
    record = {
        "case_id": case_id,
        "fixture_version": fixture.version,
        "question": CASE_QUESTIONS[case_id],
        "answer": result,
    }
    if case_id == "airline":
        record["evidence"] = {
            "notices": [
                {
                    "notice_id": notice.notice_id,
                    "classification": notice.classification,
                }
                for notice in fixture.notices
            ],
            "flight_count_ids": [row.record_id for row in fixture.flight_counts],
        }

    _, reference_path = paths(case_id, fixture_id)
    reference_path.parent.mkdir(parents=True, exist_ok=True)
    reference_path.write_text(
        json.dumps(record, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return reference_path
