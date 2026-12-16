import json
from pathlib import Path


def load_cases(path: str | Path) -> list[dict]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def evaluate_case(case: dict, answer: str, retrieved: list[dict]) -> dict:
    answer_lower = answer.lower()
    source_ids = {item["document_id"] for item in retrieved}
    expected_sources = set(case.get("source_ids", []))
    facts = case.get("expected_facts", [])
    fact_scores = [fact.lower() in answer_lower for fact in facts]
    expected_source_presence = not expected_sources or bool(expected_sources & source_ids)
    unknown_answer = "cannot verify" in answer_lower or "insufficient" in answer_lower
    return {
        "id": case["id"],
        "category": case["category"],
        "structure_valid": isinstance(answer, str) and bool(answer.strip()),
        "source_presence": expected_source_presence,
        "facts_found": sum(fact_scores),
        "facts_total": len(facts),
        "unknown_answer": unknown_answer,
        "grounded": expected_source_presence and (all(fact_scores) if facts else True),
    }
