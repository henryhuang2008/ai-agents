"""Evaluate Stage 4 development references using the normal online workflow."""

import json
from pathlib import Path

from grounding.retrieval import ground_question
from settings import OnlineSettings


PROJECT_DIR = Path(__file__).resolve().parents[1]
CATALOG_DIR = PROJECT_DIR.parent / "data" / "catalog"
QUESTIONS_PATH = Path(__file__).with_name("stage4-questions.json")
REPORT_PATH = PROJECT_DIR / "reports" / "stage4-grounding.json"


def main() -> int:
    cases = json.loads(QUESTIONS_PATH.read_text(encoding="utf-8"))
    outcomes = []
    for case in cases:
        settings = OnlineSettings.from_environment(case["profile"])
        result = ground_question(case["question"], settings, CATALOG_DIR)
        selected = sorted(result["context"]["objects"]) if result["context"] else []
        passed = result["status"] == case["status"] and selected == sorted(case["objects"])
        outcomes.append({
            "id": case["id"], "profile": case["profile"], "expected_status": case["status"],
            "expected_objects": case["objects"], "status": result["status"], "objects": selected,
            "candidates": result["candidates"], "embedding_tokens": result["embedding_tokens"],
            "catalog_version": result["catalog_version"], "passed": passed,
        })
        print(f"{case['id']} {'PASS' if passed else 'FAIL'} {result['status']}: {', '.join(selected)}")

    answerable = [case for case in outcomes if case["expected_status"] == "ready"]
    recall = sum(set(case["expected_objects"]) <= set(case["objects"]) for case in answerable) / len(answerable)
    passed = sum(case["passed"] for case in outcomes)
    summary = {"cases": outcomes, "passed": passed, "total": len(outcomes), "required_object_recall": recall,
               "embedding_tokens": sum(case["embedding_tokens"] for case in outcomes)}
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"Reference checks: {passed}/{len(outcomes)}. Required-object recall: {recall:.1%}.")
    print(f"Report: {REPORT_PATH}")
    return int(passed != len(outcomes))


if __name__ == "__main__":
    raise SystemExit(main())
