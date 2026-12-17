import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from cot_patterns.cases.airline import load_fixture as load_airline, reference as airline_reference
from cot_patterns.cases.subway import load_fixture as load_subway, reference as subway_reference
from cot_patterns.cases.taxi import load_fixture as load_taxi, reference as taxi_reference
from cot_patterns.evaluation.taxi import score as score_taxi
from cot_patterns.models import AirlineFixture


ROOT = Path(__file__).resolve().parents[1]


def test_taxi_fixture_has_frozen_signed_mismatches():
    fixture = load_taxi(ROOT / "mock_data" / "taxi" / "v1.json")
    answer = taxi_reference(fixture)
    assert len(fixture.trips) == 100
    assert answer["match_count"] == 82
    assert len(answer["mismatches"]) == 18
    assert any(row["difference_cents"] > 0 for row in answer["mismatches"])
    assert any(row["difference_cents"] < 0 for row in answer["mismatches"])
    assert taxi_reference(fixture) == answer


def test_subway_reference_discards_closed_route_and_accepts_ties():
    fixture = load_subway(ROOT / "mock_data" / "subway" / "v1.json")
    answer = subway_reference(fixture)
    assert {route["route_id"] for route in answer["routes"]} == {"R-RIVER", "R-EAST"}
    assert answer["earliest_arrival"].endswith("08:45:00-04:00")
    assert "R-QUICK-TRANSFER" not in {route["route_id"] for route in answer["routes"]}


def test_airline_reference_uses_shared_airports_and_reports_peak_gap():
    fixture = load_airline(ROOT / "mock_data" / "airline" / "v1.json")
    answer = airline_reference(fixture)
    assert len(answer["days"]) == 11
    day = next(row for row in answer["days"] if row["date"] == "2026-07-05")
    assert "LAX" in day["excluded_airports"]
    assert answer["largest_absolute_gap_days"] == ["2026-07-06"]
    assert all(row["shared_airports"] for row in answer["days"])


def test_fixture_files_are_json_and_keep_reference_separate():
    for case in ("taxi", "subway", "airline"):
        data = json.loads((ROOT / "mock_data" / case / "v1.json").read_text(encoding="utf-8"))
        assert data["case"] == case
        assert not any(key in data for key in ("reference", "match_flags", "answer"))


def test_zero_mismatch_taxi_sample_scores_without_division():
    ref = {"match_count": 1, "mismatches": []}
    assert score_taxi(ref, {"match_count": 1, "mismatches": []})["exact"] is True
    assert score_taxi(ref, {"match_count": 1, "mismatches": [{"trip_id": "extra", "difference_cents": 1}]})["exact"] is False


def test_airline_fixture_rejects_impossible_cancellation_counts():
    data = json.loads((ROOT / "mock_data" / "airline" / "v1.json").read_text(encoding="utf-8"))
    data["flight_counts"][0]["cancelled"] = data["flight_counts"][0]["scheduled"] + 1
    with pytest.raises(ValidationError, match="cancelled flights cannot exceed scheduled"):
        AirlineFixture.model_validate(data)
