"""Deterministic reference checks; citation existence is not semantic support."""
from decimal import Decimal

from cot_research.models import Answer, Question


def evaluate(record: dict, question: Question, packet: dict) -> dict:
    result = {"run_id": record["run_id"], "question_id": question.id, "ticker": question.ticker,
              "split": question.split, "family": question.family, "condition": record["condition"],
              "repetition": record["repetition"], "status": record["status"],
              "numerical_eligible": bool(question.expected), "numerical_pass": False,
              "citation_ids_valid": False, "required_citation_present": False,
              "citation_semantic_support": "not independently reviewed", "interpretation_review": "provisional"}
    if record["status"] != "completed":
        return result
    answer = Answer.model_validate(record["answer"])
    correct = {key: key in answer.values and abs(answer.values[key]-expected) <= question.tolerance
               for key, expected in question.expected.items()}
    known = {x["id"] for x in packet["evidence"]}
    result.update(value_checks=correct, period_correct=answer.period == question.period,
                  unit_correct=answer.unit == question.unit,
                  citation_ids_valid=bool(answer.citations) and set(answer.citations) <= known,
                  required_citation_present=set(question.required_evidence) <= set(answer.citations))
    if question.expected:
        result["numerical_pass"] = (all(correct.values()) and set(answer.values) == set(question.expected)
                                     and result["period_correct"] and result["unit_correct"])
    return result
