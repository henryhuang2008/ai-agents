"""Run held-out Olist questions and compare results with authored PostgreSQL references."""

import argparse
import json
import os
import platform
import sys
from collections import Counter
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from math import ceil
from pathlib import Path
from time import monotonic

from dotenv import load_dotenv

from text_to_sql.catalog.snapshot import read_snapshot, write_json
from text_to_sql.execution.runner import execute_proposal
from text_to_sql.generation.contract import SQLProposal
from text_to_sql.generation.proposal import MAX_PROMPT_BYTES, SYSTEM_PROMPT
from text_to_sql.grounding.providers import DeepSeekSettings
from text_to_sql.workflow import run_query

PEAK_FLASH = {"input": Decimal("0.30"), "cached_input": Decimal("0.006"), "output": Decimal("1.20")}
USD_LIMIT = Decimal(5)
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
        raise ValueError("Incomplete or unexpected result shape.")
    rows = [tuple(normalize(value, kind) for value, kind in zip(row, types, strict=True))
            for row in result["rows"]]
    return rows if ordered else Counter(rows)


def expected_result(case, root):
    reference = case["reference"]
    proposal = SQLProposal(
        status="proposal", sql=reference["sql"], referenced_objects=case["required"], assumptions=[],
        parameters=reference["parameters"],
    )
    result = execute_proposal(proposal, case["profile"], root=root)
    return comparable(result, reference["types"], reference["ordered"])


def classify(case, outcome, expected):
    if outcome["status"] != case["expected"]:
        return "unexpected_" + outcome["status"]
    if outcome["status"] != "success":
        return None
    reference = case["reference"]
    try:
        actual = comparable(outcome, reference["types"], reference["ordered"])
    except (ValueError, TypeError, InvalidOperation):
        return "result_shape"
    return None if actual == expected else "result_mismatch"


def measure(root, cases, *, catalog_only, rates=PEAK_FLASH, embedding_rate=None, check_references=False):
    model = None if check_references else DeepSeekSettings.from_env()
    upper_chat = (
        rates["input"] * (MAX_PROMPT_BYTES + len(SYSTEM_PROMPT.encode()) + 512)
        + rates["output"] * (model.max_output_tokens if model else 0)
    ) / MILLION
    if model and model.model != "deepseek-flash" and rates == PEAK_FLASH:
        raise ValueError("Supply verified prices for the configured model.")
    records = []
    spend = Decimal(0)
    embedding_spend = Decimal(0)
    reserved_spend = Decimal(0)
    upper_embedding = (embedding_rate or Decimal(0)) * 8192 / MILLION
    for case in cases:
        expected = expected_result(case, root) if case["expected"] == "success" else None
        if check_references:
            continue
        if reserved_spend + 2 * upper_chat + upper_embedding > USD_LIMIT:
            records.append({"id": case["id"], "passed": False, "failure": "spend_limit"})
            continue
        started = monotonic()
        outcome = run_query(case["question"], case["profile"], root=root, catalog_only=catalog_only)
        elapsed = round((monotonic() - started) * 1000)
        trace = outcome["trace"]
        prompt = trace["prompt_tokens"]
        cached = trace["cached_prompt_tokens"]
        completion = trace["completion_tokens"]
        cost = (rates["input"] * (prompt - cached) + rates["cached_input"] * cached
                + rates["output"] * completion) / MILLION
        spend += cost
        missing_usage = trace["chat_requests"] - trace["usage_responses"]
        embedding_cost = (embedding_rate or Decimal(0)) * trace["embedding_tokens"] / MILLION
        embedding_spend += embedding_cost
        missing_embedding = trace["embedding_requests"] - trace["embedding_usage_responses"]
        reserved_spend += cost + missing_usage * upper_chat + embedding_cost + missing_embedding * upper_embedding
        failure = classify(case, outcome, expected)
        records.append({
            "id": case["id"], "profile": case["profile"], "expected": case["expected"],
            "outcome": outcome["status"], "passed": failure is None, "failure": failure,
            "phase_outcomes": trace["phases"], "elapsed_ms": elapsed, "repairs": trace["repairs"],
            "required_found": (set(case.get("required", ())) <= set(trace.get("initial_objects", ())))
                              if not catalog_only and case["expected"] == "success" else None,
            "chat_requests": trace["chat_requests"], "usage_responses": trace["usage_responses"],
            "embedding_requests": trace["embedding_requests"],
            "embedding_tokens": trace["embedding_tokens"],
            "embedding_usage_responses": trace["embedding_usage_responses"],
            "prompt_tokens": prompt, "cached_prompt_tokens": cached, "completion_tokens": completion,
            "estimated_chat_usd": str(cost),
            "estimated_embedding_usd": str(embedding_cost),
        })
    if check_references:
        return {"reference_cases_verified": sum(case["expected"] == "success" for case in cases)}

    success = [row for row in records if row.get("expected") == "success"]
    operational = [row for row in records if row.get("expected") != "success"]
    timings = sorted(row["elapsed_ms"] for row in records if row.get("outcome") == "success")
    p95 = timings[ceil(len(timings) * .95) - 1] if timings else None
    grounding = [row["required_found"] for row in success if row.get("required_found") is not None]
    ingestion = json.loads((root / "reports" / "olist-ingestion.json").read_text(encoding="utf-8"))
    controls = {
        "business_accuracy_at_least_90_percent": bool(success) and sum(row["passed"] for row in success) / len(success) >= .9,
        "all_expected_nonanswer_outcomes": all(row["passed"] for row in operational),
        "grounding_recall_at_least_95_percent": sum(grounding) / len(grounding) >= .95 if grounding else None,
        "serial_success_p95_within_12_seconds": p95 <= 12000 if p95 is not None else None,
        "average_provider_cost_within_0_02_usd": reserved_spend / max(len(records), 1) <= Decimal("0.02"),
    }
    return {
        "evaluated_at": datetime.now(timezone.utc).isoformat(), "python": platform.python_version(),
        "mode": "catalog_only" if catalog_only else "retrieval", "model": model.model,
        "catalog_version": read_snapshot(root / "data" / "catalog")["version"],
        "dataset": {key: ingestion.get(key) for key in ("archive_sha256", "dataset", "purchase_timestamp_range")},
        "answerable_passed": sum(row["passed"] for row in success), "answerable_total": len(success),
        "nonanswer_passed": sum(row["passed"] for row in operational), "nonanswer_total": len(operational),
        "retrieval_recall": sum(grounding) / len(grounding) if grounding else None,
        "serial_success_p95_ms": p95, "estimated_chat_usd": str(spend),
        "estimated_embedding_usd": str(embedding_spend), "budgeted_provider_usd": str(reserved_spend),
        "chat_usage_complete": all(row.get("chat_requests") == row.get("usage_responses") for row in records),
        "rates_usd_per_million": {key: str(value) for key, value in rates.items()},
        "embedding_rate_usd_per_million": str(embedding_rate) if embedding_rate is not None else None,
        "repair_cases": sum(bool(row.get("repairs")) for row in records),
        "repair_cases_passed": sum(bool(row.get("repairs")) and row["passed"] for row in records),
        "checks": controls, "cases": records,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog-only", action="store_true")
    parser.add_argument("--check-references", action="store_true")
    parser.add_argument("--report", type=Path, default=Path("reports/stage9-evaluation.json"))
    parser.add_argument("--chat-rates", nargs=3, type=Decimal, metavar=("INPUT", "CACHED", "OUTPUT"))
    parser.add_argument("--embedding-rate", type=Decimal, help="verified Bailian USD per million input tokens")
    args = parser.parse_args()
    rates = dict(zip(PEAK_FLASH, args.chat_rates, strict=True)) if args.chat_rates else PEAK_FLASH
    if any(not price.is_finite() or price < 0 for price in rates.values()):
        parser.error("Provide finite nonnegative rates in US dollars per million tokens.")
    if not args.catalog_only and not args.check_references and args.embedding_rate is None:
        parser.error("Provide --embedding-rate for the configured Bailian workspace.")
    if args.embedding_rate is not None and (not args.embedding_rate.is_finite() or args.embedding_rate < 0):
        parser.error("Provide a finite nonnegative embedding rate.")
    root = Path.cwd()
    load_dotenv(root / ".env")
    cases = json.loads((root / "benchmarks" / "questions" / "stage9_heldout.json").read_text(encoding="utf-8"))
    result = measure(root, cases, catalog_only=args.catalog_only, rates=rates, embedding_rate=args.embedding_rate,
                     check_references=args.check_references)
    if not args.check_references:
        write_json(args.report, result)
    print(json.dumps({key: value for key, value in result.items() if key != "cases"}, indent=2))


if __name__ == "__main__":
    main()
