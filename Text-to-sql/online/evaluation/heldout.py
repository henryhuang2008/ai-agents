"""Evaluate the normal online workflow against independently authored SQL references."""

from collections import Counter
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
import json
from math import ceil
from pathlib import Path
import platform

from execution.runner import execute_proposal
from generation.contract import SQLProposal
from generation.deepseek import DeepSeekConfig
from generation.proposal import MAX_PROMPT_BYTES, SYSTEM_PROMPT
from grounding.artifacts import read_published_catalog
from settings import OnlineSettings
from workflow.budget import RecoveryLimits
from workflow.query import run_query


PROJECT_DIR = Path(__file__).resolve().parents[1]
CATALOG_DIR = PROJECT_DIR.parent / "data" / "catalog"
QUESTIONS_PATH = Path(__file__).with_name("stage9-heldout.json")
REPORT_PATH = PROJECT_DIR / "reports" / "stage9-evaluation.json"
AUDIT_PATH = PROJECT_DIR / "reports" / "query-audit.jsonl"
CASE_LIMIT = None
LIMITS = RecoveryLimits()
USD_LIMIT = Decimal("5")
CHAT_RATES = {"input": Decimal("0.30"), "cached_input": Decimal("0.006"), "output": Decimal("1.20")}
EMBEDDING_CNY_PER_MILLION = Decimal("0.51")
PLANNING_CNY_PER_USD = Decimal("7")
MILLION = Decimal(1_000_000)


def normalize(value, kind):
    if value is None:
        return None
    if kind in ("money", "rate", "integer"):
        if isinstance(value, bool):
            raise ValueError("A boolean is not a numeric result.")
        number = Decimal(str(value))
        if not number.is_finite():
            raise ValueError("Expected a finite number.")
        if kind == "integer":
            if number != number.to_integral_value():
                raise ValueError("Expected an integer result.")
            return number
        return number.quantize(Decimal("0.01" if kind == "money" else "0.0001"))
    if kind == "date":
        if "T" in value or " " in value:
            stamp = datetime.fromisoformat(value)
            if stamp.time().isoformat() != "00:00:00" or stamp.utcoffset() is not None:
                raise ValueError("Expected a calendar date or naive midnight.")
            return stamp.date().isoformat()
        return date.fromisoformat(value).isoformat()
    if kind == "text" and isinstance(value, str):
        return value
    raise ValueError("Unexpected result type.")


def comparable(result, types, ordered):
    if result["truncated"] or len(result["columns"]) != len(types):
        raise ValueError("Unexpected or incomplete result shape.")
    rows = [tuple(normalize(value, kind) for value, kind in zip(row, types, strict=True)) for row in result["rows"]]
    return rows if ordered else Counter(rows)


def expected_result(case, settings, published):
    reference = case["reference"]
    proposal = SQLProposal(status="proposal", sql=reference["sql"], referenced_objects=case["required"],
                           assumptions=[], parameters=reference["parameters"])
    profile = published.catalog["profiles"][settings.profile]
    context = {**profile, "catalog_version": published.version}
    return execute_proposal(proposal, settings, CATALOG_DIR, context)


def classify(case, outcome, expected):
    if outcome["status"] != case["expected"]:
        return "unexpected_" + outcome["status"]
    if outcome["status"] != "success":
        return None
    reference = case["reference"]
    try:
        actual = comparable(outcome, reference["types"], reference["ordered"])
        expected_rows = comparable(expected, reference["types"], reference["ordered"])
    except (ValueError, TypeError, InvalidOperation):
        return "result_shape"
    return None if actual == expected_rows else "result_mismatch"


def main(questions_path=QUESTIONS_PATH, report_path=REPORT_PATH) -> int:
    cases = json.loads(questions_path.read_text(encoding="utf-8"))[:CASE_LIMIT]
    published = read_published_catalog(CATALOG_DIR)
    settings_by_profile = {name: OnlineSettings.from_environment(name) for name in ("sales", "delivery")}
    config = DeepSeekConfig.from_settings(settings_by_profile["sales"])
    if config.model != "deepseek-flash":
        raise ValueError("Update the verified evaluation cost rates for the configured DeepSeek model.")
    if published.manifest["embedding"]["model"] != "text-embedding-v4":
        raise ValueError("Update the verified evaluation cost rate for the configured embedding model.")

    expected = {case["id"]: expected_result(case, settings_by_profile[case["profile"]], published)
                for case in cases if case["expected"] == "success"}
    print(f"Verified {len(expected)} independent reference queries before provider calls.")
    embedding_rate = EMBEDDING_CNY_PER_MILLION / PLANNING_CNY_PER_USD
    upper_chat = (CHAT_RATES["input"] * (MAX_PROMPT_BYTES + len(SYSTEM_PROMPT.encode("utf-8")) + 1024)
                  + CHAT_RATES["output"] * config.max_output_tokens) / MILLION
    upper_embedding = embedding_rate * 8192 / MILLION
    reserved = Decimal(0)
    total_chat = Decimal(0)
    total_embedding = Decimal(0)
    records = []
    for case in cases:
        if reserved + LIMITS.provider_requests * max(upper_chat, upper_embedding) > USD_LIMIT:
            records.append({"id": case["id"], "expected": case["expected"], "passed": False, "failure": "spend_limit"})
            continue
        result = run_query(case["question"], settings_by_profile[case["profile"]], CATALOG_DIR,
                           limits=LIMITS, audit_path=AUDIT_PATH)
        trace = result["trace"]
        cost = (CHAT_RATES["input"] * (trace["prompt_tokens"] - trace["cached_prompt_tokens"])
                + CHAT_RATES["cached_input"] * trace["cached_prompt_tokens"]
                + CHAT_RATES["output"] * trace["completion_tokens"]) / MILLION
        embedding_cost = embedding_rate * trace["embedding_tokens"] / MILLION
        total_chat += cost
        total_embedding += embedding_cost
        reserved += (cost + embedding_cost + (trace["chat_requests"] - trace["chat_usage_responses"]) * upper_chat
                     + (trace["embedding_requests"] - trace["embedding_usage_responses"]) * upper_embedding)
        failure = classify(case, result, expected.get(case["id"]))
        record = {"id": case["id"], "profile": case["profile"], "expected": case["expected"],
                  "outcome": result["status"], "passed": failure is None, "failure": failure,
                  "required_found": set(case["required"]) <= set(trace["initial_objects"]) if case["expected"] == "success" else None,
                  "phase_outcomes": trace["phases"], "elapsed_ms": trace["elapsed_ms"], "repairs": trace["repairs"],
                  "prompt_tokens": trace["prompt_tokens"], "completion_tokens": trace["completion_tokens"],
                  "embedding_tokens": trace["embedding_tokens"], "chat_requests": trace["chat_requests"],
                  "embedding_requests": trace["embedding_requests"], "chat_usage_responses": trace["chat_usage_responses"],
                  "embedding_usage_responses": trace["embedding_usage_responses"],
                  "estimated_chat_usd": str(cost), "estimated_embedding_usd": str(embedding_cost)}
        if failure and case["expected"] == "success":
            record["expected_rows"] = expected[case["id"]]["rows"]
            record["actual_rows"] = result.get("rows")
            record["generated_sql"] = result.get("sql")
        records.append(record)
        print(f"{case['id']} {'PASS' if not failure else 'FAIL'} {result['status']} ({trace['elapsed_ms']} ms)")

    answerable = [case for case in records if case["expected"] == "success"]
    nonanswer = [case for case in records if case["expected"] != "success"]
    timings = sorted(case["elapsed_ms"] for case in records if case.get("outcome") == "success")
    p95 = timings[ceil(len(timings) * .95) - 1] if timings else None
    correct = sum(case["passed"] for case in answerable)
    recall = sum(bool(case.get("required_found")) for case in answerable) / len(answerable) if answerable else None
    ingestion_path = PROJECT_DIR.parent / "offline" / "data" / "reports" / "olist-ingestion.json"
    ingestion = json.loads(ingestion_path.read_text(encoding="utf-8")) if ingestion_path.is_file() else {}
    checks = {"answer_accuracy_at_least_90_percent": bool(answerable) and correct / len(answerable) >= .90,
              "all_expected_nonanswers": all(case["passed"] for case in nonanswer),
              "required_object_recall_at_least_95_percent": recall is not None and recall >= .95,
              "serial_success_p95_at_most_12_seconds": p95 is not None and p95 <= 12000,
              "average_provider_estimate_at_most_0_02_usd": reserved / max(len(records), 1) <= Decimal("0.02"),
              "budget_within_5_usd": reserved <= USD_LIMIT}
    summary = {"evaluated_at": datetime.now(timezone.utc).isoformat(), "python": platform.python_version(),
               "question_set": questions_path.name,
               "catalog_version": published.version, "source_catalog_version": published.manifest["source_catalog_version"],
               "embedding": published.manifest["embedding"], "model": config.model,
               "dataset": {key: ingestion.get(key) for key in ("dataset", "dataset_version", "archive_sha256", "purchase_timestamp_range")},
               "answerable_passed": correct, "answerable_total": len(answerable),
               "nonanswer_passed": sum(case["passed"] for case in nonanswer), "nonanswer_total": len(nonanswer),
               "retrieval_recall": recall, "serial_success_p95_ms": p95,
               "estimated_chat_usd": str(total_chat), "estimated_embedding_usd": str(total_embedding),
               "budgeted_total_usd": str(reserved), "embedding_rate_cny_per_million": str(EMBEDDING_CNY_PER_MILLION),
               "planning_cny_per_usd": str(PLANNING_CNY_PER_USD),
               "chat_rates_usd_per_million": {key: str(value) for key, value in CHAT_RATES.items()},
               "checks": checks, "cases": records}
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in summary.items() if key != "cases"}, indent=2))
    return int(not all(checks.values()))


if __name__ == "__main__":
    raise SystemExit(main())
