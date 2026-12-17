from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

from ..models import SubwayFixture


def load_fixture(path: Path) -> SubwayFixture:
    return SubwayFixture.model_validate_json(path.read_text(encoding="utf-8"))


def route_is_valid(route: dict[str, Any], closure: dict[str, Any],
                   minimum_transfer_minutes: int = 0,
                   origin: str | None = None, destination: str | None = None,
                   earliest_departure: str | None = None) -> bool:
    if origin and route["stations"][0] != origin:
        return False
    if destination and route["stations"][-1] != destination:
        return False
    departure = datetime.fromisoformat(route["departure_time"])
    arrival = datetime.fromisoformat(route["arrival_time"])
    if arrival < departure or (
        earliest_departure and departure < datetime.fromisoformat(earliest_departure)
    ):
        return False
    start = datetime.fromisoformat(closure["start"])
    end = datetime.fromisoformat(closure["end"])
    for segment in route["segments"]:
        if segment["segment_id"] != closure["segment_id"]:
            continue
        when = datetime.fromisoformat(segment["time"])
        if start <= when < end:
            return False
    if any(transfer["minutes"] < minimum_transfer_minutes for transfer in route.get("transfers", [])):
        return False
    return True


def reference(fixture: SubwayFixture) -> dict[str, Any]:
    data = fixture.model_dump(mode="json")
    candidates = [
        route for route in data["routes"]
        if route_is_valid(
            route, data["closure"], fixture.minimum_transfer_minutes,
            fixture.origin, fixture.destination, fixture.departure_time,
        )
    ]
    if not candidates:
        return {"status": "no_route", "routes": []}
    earliest = min(r["arrival_time"] for r in candidates)
    winners = [r for r in candidates if r["arrival_time"] == earliest]
    return {
        "status": "success",
        "earliest_arrival": earliest,
        "routes": winners,
        "valid_route_count": len(candidates),
        "closure_notice_id": data["closure"]["notice_id"],
    }


def write_reference(fixture: SubwayFixture, path: Path) -> dict[str, Any]:
    result = reference(fixture)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result
