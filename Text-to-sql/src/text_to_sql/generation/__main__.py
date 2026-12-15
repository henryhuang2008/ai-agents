"""Generate a proposal from live authorized catalog context."""

import argparse
import json
import sys
from datetime import date
from pathlib import Path

import psycopg
import yaml
from dotenv import load_dotenv

from text_to_sql.grounding.__main__ import get_context, get_grounder, load_grounding_rules
from text_to_sql.grounding.providers import DeepSeekSettings, deepseek_model, env
from text_to_sql.grounding.retrieval import early_outcome

from .proposal import generate_proposal


def reporting_coverage(root):
    report = root / "reports" / "olist-ingestion.json"
    if not report.exists():
        return None
    start, end = json.loads(report.read_text(encoding="utf-8"))["purchase_timestamp_range"]
    return {
        "first_observed_purchase_date": date.fromisoformat(start[:10]).isoformat(),
        "last_observed_purchase_date": date.fromisoformat(end[:10]).isoformat(),
    }


def ground_question(root, context, question, catalog_only):
    early = early_outcome(question, context["profile"], load_grounding_rules(root))
    if early:
        status, message = early
        # Early outcomes do not select context or require provider configuration.
        return {**context, "objects": {}, "status": status, "message": message}
    if catalog_only:
        return {**context, "status": "ready"}
    return get_grounder(root).ground(context, question)


def ask(question, profile, *, root, catalog_only=False):
    question = question.strip()
    if not question or len(question.encode("utf-8")) > 4096:
        raise ValueError("Supply a question of at most 4096 UTF-8 bytes.")
    context = get_context(root, profile)
    grounded = ground_question(root, context, question, catalog_only)
    if grounded["status"] == "ready":
        grounded["reporting_coverage"] = reporting_coverage(root)

    def chat(messages, **kwargs):
        return deepseek_model(DeepSeekSettings.from_env()).chat(messages, **kwargs)

    return generate_proposal(
        question, grounded, chat=chat, model=env("DEEPSEEK_MODEL", "deepseek-flash"),
        mode="catalog_only" if catalog_only else "retrieval",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", required=True, help="trusted local analyst profile")
    parser.add_argument("--question", required=True)
    parser.add_argument("--catalog-only", action="store_true",
                        help="use the current authorized profile catalog without embedding retrieval")
    parser.add_argument("--audit-log", type=Path, help="append the redacted generation trace to a JSONL file")
    args = parser.parse_args()
    root = Path.cwd()
    load_dotenv(root / ".env")
    result = ask(args.question, args.profile, catalog_only=args.catalog_only, root=root)
    if args.audit_log:
        args.audit_log.parent.mkdir(parents=True, exist_ok=True)
        with args.audit_log.open("a", encoding="utf-8") as log:
            log.write(json.dumps(result["trace"], ensure_ascii=True) + "\n")
    print(json.dumps(result, ensure_ascii=True, indent=2))
    return int(result["status"] == "failure")


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, RuntimeError, ValueError, KeyError, yaml.YAMLError, psycopg.Error) as error:
        sys.exit(str(error))
