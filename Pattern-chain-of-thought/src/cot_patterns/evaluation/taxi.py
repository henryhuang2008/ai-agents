from __future__ import annotations

from typing import Any


def score(reference: dict[str, Any], answer: dict[str, Any] | None) -> dict[str, Any]:
    answer = answer or {}
    expected = {row["trip_id"]: row["difference_cents"] for row in reference["mismatches"]}
    actual_rows = answer.get("mismatches", [])
    actual = {
        row.get("trip_id"): row.get("difference_cents")
        for row in actual_rows if isinstance(row, dict) and row.get("trip_id")
    }
    return {
        "match_count_correct": answer.get("match_count") == reference["match_count"],
        "expected_match_count": reference["match_count"],
        "actual_match_count": answer.get("match_count"),
        "correct_mismatch_ids": sorted(k for k, v in actual.items() if expected.get(k) == v),
        "missing_mismatch_ids": sorted(set(expected) - set(actual)),
        "extra_mismatch_ids": sorted(set(actual) - set(expected)),
        "wrong_signed_differences": sorted(k for k in set(expected) & set(actual) if expected[k] != actual[k]),
        "duplicate_mismatch_rows": len(actual_rows) - len(actual),
        "exact": answer.get("match_count") == reference["match_count"]
        and expected == actual and len(actual_rows) == len(actual),
    }
