from __future__ import annotations

from typing import Any


def score(reference: dict[str, Any], answer: dict[str, Any] | None) -> dict[str, Any]:
    answer = answer or {}
    expected_routes = {row["route_id"]: row for row in reference.get("routes", [])}
    route_id = answer.get("route_id")
    arrival = answer.get("arrival_time")
    cited_ids = set(answer.get("evidence_ids", []))
    expected_route = expected_routes.get(route_id)
    evidence_supported = bool(expected_route) and set(expected_route["evidence_ids"]).issubset(cited_ids)
    if expected_route:
        evidence_supported = evidence_supported and reference.get("closure_notice_id") in cited_ids
    return {
        "route_valid": expected_route is not None or (
            answer.get("status") == "success" and not expected_routes and route_id is None
        ),
        "earliest_arrival": arrival == reference.get("earliest_arrival"),
        "closure_explained": bool(answer.get("closure_explanation")),
        "evidence_supported": evidence_supported,
        "exact": expected_route is not None and arrival == reference.get("earliest_arrival"),
    }
