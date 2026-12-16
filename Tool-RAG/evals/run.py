import json
import os
from pathlib import Path

from tool_rag.retrieval import retrieve_tools
from tool_rag.catalog import TOOL_CATALOG
from tool_rag.workflow import run_workflow


CASES_PATH = Path(__file__).parent / "cases" / "cases.json"


def run_retrieval_evaluation() -> dict:
    cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    recalls = []
    for case in cases:
        required = set(case["required_tools"])
        shortlist = set(retrieve_tools(case["question"]))
        recalls.append({
            "id": case["id"],
            "required": sorted(required),
            "shortlist": sorted(shortlist),
            "all_required_retrieved": required.issubset(shortlist),
        })

    answerable = [row for row in recalls if row["required"]]
    recall = sum(row["all_required_retrieved"] for row in answerable) / len(answerable) if answerable else 1.0
    return {
        "catalog_tool_count": len(TOOL_CATALOG),
        "answerable_recall": recall,
        "results": recalls,
    }


def run_workflow_comparison() -> dict:
    if not os.getenv("DEEPSEEK_API_KEY"):
        return {"skipped": "DEEPSEEK_API_KEY is not configured"}

    cases = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    rows = []
    for case in cases:
        required = set(case["required_tools"])
        if not required:
            continue
        shortlist_result = run_workflow(case["question"], case["order_id"])
        baseline_result = run_workflow(case["question"], case["order_id"], all_tools=True)
        rows.append({
            "id": case["id"],
            "required": sorted(required),
            "shortlist_tools": shortlist_result["executed_tools"],
            "baseline_tools": baseline_result["executed_tools"],
            "required_called_in_shortlist": required.issubset(set(shortlist_result["executed_tools"])),
            "required_called_in_baseline": required.issubset(set(baseline_result["executed_tools"])),
            "shortlist_answer": shortlist_result["answer"],
            "baseline_answer": baseline_result["answer"],
        })
    shortlist_payload = sum(
        len(json.dumps(tool_obj.args_schema.model_json_schema()).encode("utf-8"))
        for tool_obj in TOOL_CATALOG[:3]
    )
    baseline_payload = sum(
        len(json.dumps(tool_obj.args_schema.model_json_schema()).encode("utf-8"))
        for tool_obj in TOOL_CATALOG
    )
    return {
        "catalog_tool_count": len(TOOL_CATALOG),
        "shortlist_payload_bytes_per_request": shortlist_payload,
        "all_tools_payload_bytes_per_request": baseline_payload,
        "results": rows,
    }


if __name__ == "__main__":
    print(json.dumps({
        "retrieval": run_retrieval_evaluation(),
        "workflow": run_workflow_comparison(),
    }, indent=2))
