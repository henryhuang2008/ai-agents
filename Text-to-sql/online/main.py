import json
from pathlib import Path
import sys

from execution.runner import QueryLimits
from settings import OnlineSettings
from workflow.budget import RecoveryLimits
from workflow.query import run_query


# Edit these defaults before running this project.
QUESTION = "What were monthly item sales in 2018?"
ACCESS_PROFILE = "sales"
CATALOG_DIR = Path(__file__).resolve().parents[1] / "data" / "catalog"
AUDIT_PATH = Path(__file__).resolve().parent / "reports" / "query-audit.jsonl"
SHOW_SQL = True
MAX_REPAIRS = 1
MAX_PROVIDER_REQUESTS = 7
REQUEST_DEADLINE_SECONDS = 30
MAX_RESULT_ROWS = 200
MAX_RESULT_BYTES = 1024 * 1024
TOP_K = 3
CATALOG_MAX_AGE_SECONDS = 86400
INTERACTIVE_CLARIFICATION = True


def main() -> int:
    """Run the complete online question-to-SQL workflow with editable defaults."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="backslashreplace")
    try:
        settings = OnlineSettings.from_environment(ACCESS_PROFILE)
        options = {"limits": RecoveryLimits(MAX_REPAIRS, MAX_PROVIDER_REQUESTS, REQUEST_DEADLINE_SECONDS),
                   "query_limits": QueryLimits(max_rows=MAX_RESULT_ROWS, max_bytes=MAX_RESULT_BYTES),
                   "top_k": TOP_K, "max_age_seconds": CATALOG_MAX_AGE_SECONDS, "audit_path": AUDIT_PATH}
        result = run_query(QUESTION, settings, CATALOG_DIR, **options)
        if result["status"] == "clarification" and INTERACTIVE_CLARIFICATION:
            print(result["message"])
            try:
                clarification = input("Clarification (Enter to stop): ").strip()
            except EOFError:
                clarification = ""
            if clarification:
                result = run_query(QUESTION, settings, CATALOG_DIR, clarification=clarification, **options)
    except (ValueError, ImportError) as exc:
        print(f"Configuration error: {exc}")
        return 1

    print("Online project - text to SQL")
    print(f"Question: {QUESTION}")
    print(f"Access profile: {settings.profile}")
    print(f"Status: {result['status']}")
    trace = result["trace"]
    if trace["catalog_version"]:
        print(f"Indexed catalog: {trace['catalog_version']}")
    if result.get("message"):
        print(result["message"])
    if trace["initial_objects"]:
        print("Retrieved objects: " + ", ".join(trace["initial_objects"]))
    if result["status"] == "success":
        if SHOW_SQL:
            print(f"SQL: {result['sql']}")
        print(result["explanation"])
        if result["assumptions"]:
            print("Assumptions: " + " | ".join(result["assumptions"]))
        print(json.dumps({"columns": result["columns"], "rows": result["rows"],
                          "truncated": result["truncated"]}, ensure_ascii=True, indent=2))
    print(f"Provider attempts: {trace['provider_requests']}, repairs: {trace['repairs']}, elapsed: {trace['elapsed_ms']} ms")
    if result.get("audit_warning"):
        print(result["audit_warning"])
    return int(result["status"] not in ("success", "clarification", "unsupported", "denied"))


if __name__ == "__main__":
    raise SystemExit(main())
