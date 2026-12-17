from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from ..models import TaxiFixture


def load_fixture(path: Path) -> TaxiFixture:
    return TaxiFixture.model_validate_json(path.read_text(encoding="utf-8"))


def reference(fixture: TaxiFixture) -> dict[str, Any]:
    mismatches = []
    for trip in fixture.trips:
        total = (
            trip.base_fare_cents
            + trip.surcharges_cents
            + trip.tip_cents
            + trip.tolls_cents
        )
        difference = trip.recorded_total_cents - total
        if difference:
            mismatches.append({"trip_id": trip.trip_id, "difference_cents": difference})
    return {
        "trip_count": len(fixture.trips),
        "match_count": len(fixture.trips) - len(mismatches),
        "mismatches": mismatches,
        "difference_sign": "recorded total minus fare component sum",
    }


def write_reference(fixture: TaxiFixture, path: Path) -> dict[str, Any]:
    result = reference(fixture)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result
