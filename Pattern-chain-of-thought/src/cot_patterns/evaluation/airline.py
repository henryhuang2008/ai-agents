from __future__ import annotations

import math
from typing import Any


def score(reference: dict[str, Any], answer: dict[str, Any] | None,
          evidence: dict[str, Any] | None = None) -> dict[str, Any]:
    answer = answer or {}
    expected = {row["date"]: row for row in reference["days"]}
    supplied = {row.get("date"): row for row in answer.get("days", []) if row.get("date")}
    correct = []
    counts_correct = []
    rates_correct = []
    for day, row in supplied.items():
        target = expected.get(day)
        if not target:
            continue
        if row.get("focal_counts") == target.get("focal_counts") and row.get("comparison_counts") == target.get("comparison_counts"):
            counts_correct.append(day)
        if all(
            isinstance(row.get(key), (int, float))
            and math.isclose(row[key], target[key], abs_tol=0.01)
            for key in ("focal_rate_pct", "weighted_comparison_rate_pct", "gap_percentage_points")
        ):
            rates_correct.append(day)
        if day in counts_correct and day in rates_correct:
            correct.append(day)
    evidence = evidence or {}
    source_labels = {
        row["notice_id"]: row["classification"]
        for row in evidence.get("notices", [])
    }
    source_labels.update({record_id: "documented_finding" for record_id in evidence.get("flight_count_ids", [])})
    claim_reviews = []
    for claim in answer.get("claims", []):
        ids = claim.get("evidence_ids", [])
        cited_labels = [source_labels[item] for item in ids if item in source_labels]
        label = claim.get("label", "unresolved")
        label_supported = (
            (label == "documented_finding" and "documented_finding" in cited_labels)
            or (label == "attributed_explanation" and "attributed_explanation" in cited_labels)
            or (label == "unresolved" and (
                not ids or "unresolved" in cited_labels
            ))
        )
        claim_reviews.append({
            "claim": claim.get("claim", ""),
            "evidence_ids_exist": bool(ids) and all(item in source_labels for item in ids),
            "label": label,
            "label_supported_by_sources": label_supported,
        })
    return {
        "correct_days": sorted(correct),
        "counts_correct_days": sorted(counts_correct),
        "rates_correct_days": sorted(rates_correct),
        "missing_days": sorted(set(expected) - set(supplied)),
        "extra_days": sorted(set(supplied) - set(expected)),
        "coverage_correct_days": sorted(
            day for day, row in supplied.items()
            if day in expected and sorted(row.get("shared_airports", [])) == sorted(expected[day]["shared_airports"])
            and sorted(row.get("excluded_airports", [])) == sorted(expected[day]["excluded_airports"])
        ),
        "largest_gap_days_correct": sorted(answer.get("largest_absolute_gap_days", []))
        == sorted(reference["largest_absolute_gap_days"]),
        "claim_reviews": claim_reviews,
        "supported_claim_count": sum(review["label_supported_by_sources"] for review in claim_reviews),
    }
