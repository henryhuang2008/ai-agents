from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from ..models import AirlineFixture


def load_fixture(path: Path) -> AirlineFixture:
    return AirlineFixture.model_validate_json(path.read_text(encoding="utf-8"))


def reference(fixture: AirlineFixture) -> dict[str, Any]:
    days: dict[str, list[dict[str, Any]]] = defaultdict(list)
    data = fixture.model_dump(mode="json")
    for row in data["flight_counts"]:
        days[row["date"]].append(row)
    focal = data["focal_carrier"]
    comparison_carriers = set(data["carrier_groups"]["comparison"])
    results = []
    exact_gaps: dict[str, float] = {}
    for day, rows in sorted(days.items()):
        by_airport: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for row in rows:
            by_airport[row["airport"]].append(row)
        shared = []
        excluded = []
        weighted_cancelled = 0
        weighted_scheduled = 0
        focal_scheduled = focal_cancelled = 0
        other_counts = {"scheduled": 0, "cancelled": 0}
        for airport, airport_rows in sorted(by_airport.items()):
            focal_row = next((r for r in airport_rows if r["carrier"] == focal), None)
            comp_rows = [r for r in airport_rows if r["carrier"] in comparison_carriers]
            comp_scheduled = sum(r["scheduled"] for r in comp_rows)
            comp_cancelled = sum(r["cancelled"] for r in comp_rows)
            if not focal_row or not comp_scheduled or focal_row["scheduled"] <= 0:
                excluded.append(airport)
                continue
            shared.append(airport)
            focal_scheduled += focal_row["scheduled"]
            focal_cancelled += focal_row["cancelled"]
            weighted_cancelled += focal_row["scheduled"] * comp_cancelled / comp_scheduled
            weighted_scheduled += focal_row["scheduled"]
            other_counts["scheduled"] += comp_scheduled
            other_counts["cancelled"] += comp_cancelled
        if not shared or not weighted_scheduled:
            continue
        focal_rate = 100 * focal_cancelled / focal_scheduled
        other_rate = 100 * weighted_cancelled / weighted_scheduled
        exact_gaps[day] = focal_rate - other_rate
        results.append({
            "date": day,
            "shared_airports": shared,
            "excluded_airports": excluded,
            "focal_counts": {"scheduled": focal_scheduled, "cancelled": focal_cancelled},
            "comparison_counts": other_counts,
            "focal_rate_pct": round(focal_rate, 4),
            "weighted_comparison_rate_pct": round(other_rate, 4),
            "gap_percentage_points": round(focal_rate - other_rate, 4),
        })
    max_gap = max((abs(gap) for gap in exact_gaps.values()), default=0)
    largest_days = [
        day for day, gap in exact_gaps.items()
        if abs(abs(gap) - max_gap) <= 1e-12
    ]
    return {
        "days": results,
        "largest_absolute_gap_days": largest_days,
        "largest_absolute_gap_pp": round(max_gap, 4),
    }


def write_reference(fixture: AirlineFixture, path: Path) -> dict[str, Any]:
    result = reference(fixture)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    return result
