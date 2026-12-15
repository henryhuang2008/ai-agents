"""Stage 3 entry points for provider checks, index preparation, and schema grounding."""

import argparse
import json
import sys
from pathlib import Path

import psycopg
import yaml
from dotenv import load_dotenv

from text_to_sql.catalog.__main__ import connect_catalog, load_current_content
from text_to_sql.catalog.snapshot import authorized_context, read_snapshot

from .providers import BailianEmbedding, BailianSettings, DeepSeekSettings, check_deepseek
from .retrieval import Grounder


def get_context(root, profile):
    snapshot = read_snapshot(root / "data" / "catalog")
    with connect_catalog() as connection:
        live = load_current_content(connection, root)
    context = authorized_context(snapshot, live, profile)
    if "indexes" in snapshot:
        context["active_index_version"] = snapshot["indexes"].get(profile)
    return context


def load_grounding_rules(root):
    configuration = yaml.safe_load((root / "configs" / "business" / "grounding.yaml").read_text(encoding="utf-8"))
    return configuration["rules"]


def get_grounder(root, settings=None):
    settings = settings or BailianSettings.from_env()
    return Grounder(
        BailianEmbedding(settings), settings.index_metadata(), root / "data" / "catalog" / "grounding",
        load_grounding_rules(root),
    )


def verify_provider(provider):
    if provider == "deepseek":
        return check_deepseek(DeepSeekSettings.from_env())
    settings = BailianSettings.from_env()
    embedding = BailianEmbedding(settings)
    vectors = embedding.get_text_embedding_batch(["Example order metadata.", "Example product metadata."])
    query = embedding.get_query_embedding("Example sales question.")
    return {
        **settings.index_metadata(), "verified": True,
        "document_vectors": len(vectors), "query_dimensions": len(query),
    }


def evaluate(root, grounder):
    path = root / "benchmarks" / "questions" / "stage3_grounding.json"
    questions = json.loads(path.read_text(encoding="utf-8"))
    details = []
    correct_tables = total_tables = complete_paths = total_paths = 0
    for case in questions:
        context = get_context(root, case["profile"])
        result = grounder.ground(context, case["question"])
        expected_objects = set(case["objects"])
        required_edges = set(case.get("relationships", []))
        missing = expected_objects - result.get("objects", {}).keys()
        found_edges = {edge["id"] for edge in result.get("relationships", [])}
        missing_edges = required_edges - found_edges
        total_tables += len(expected_objects)
        correct_tables += len(expected_objects - missing)
        total_paths += int(bool(required_edges))
        complete_paths += int(bool(required_edges) and not missing_edges)
        details.append({
            "id": case["id"], "status": result["status"],
            "passed": result["status"] == case["status"] and not missing and not missing_edges,
            "missing_objects": sorted(missing), "missing_relationships": sorted(missing_edges),
        })
    return {
        "embedding": grounder.embedding_metadata,
        "passed_cases": sum(item["passed"] for item in details), "total_cases": len(details),
        "required_objects_found": correct_tables, "required_objects_total": total_tables,
        "complete_join_cases": complete_paths, "join_cases_total": total_paths,
        "cases": details,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    verify = commands.add_parser("verify-provider", help="send a minimal synthetic provider request")
    verify.add_argument("provider", choices=("deepseek", "bailian"))
    index = commands.add_parser("index", help="prepare approved embeddings for one trusted profile")
    index.add_argument("--profile", required=True)
    ground = commands.add_parser("ground", help="retrieve authorized context without running SQL")
    ground.add_argument("--profile", required=True)
    ground.add_argument("--question", required=True)
    ground.add_argument("--top-k", type=int, default=3)
    commands.add_parser("evaluate", help="compare grounding with the initial reference questions")
    args = parser.parse_args()

    root = Path.cwd()
    load_dotenv(root / ".env")
    if args.command == "verify-provider":
        result = verify_provider(args.provider)
    else:
        grounder = get_grounder(root)
        if args.command == "evaluate":
            result = evaluate(root, grounder)
        else:
            context = get_context(root, args.profile)
            if args.command == "index":
                result = grounder.prepare(context)
            else:
                result = grounder.ground(context, args.question, top_k=args.top_k)
    print(json.dumps(result, ensure_ascii=True, indent=2))
    if args.command == "evaluate" and result["passed_cases"] != result["total_cases"]:
        return 1
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, RuntimeError, ValueError, KeyError, yaml.YAMLError, psycopg.Error) as error:
        sys.exit(str(error))
