"""Opt-in real-model evaluations. Expected outcomes stay outside the agent's file view."""

import argparse
import asyncio
from contextlib import asynccontextmanager
from datetime import UTC, datetime
import json
import os
from pathlib import Path
import socket
import subprocess
import time
from uuid import uuid4

from business_skill_runner.config import ConfigurationError, load_settings
from business_skill_runner.mcp_client import MCPClientError, connect_business_data
from business_skill_runner.runner import run, save_result

CASES = [
    ("invoice", "Does invoice INV-1042 from supplier SUP-018 match the purchase order and received goods? Use the sample policy and identify the next owner.", "review-supplier-invoice", "hold", {"RECEIPT_SHORTFALL"}, "receiving"),
    ("onboarding", "Review supplier application APP-2002 using the sample policy. Which checks or documents are missing and who should act next?", "review-supplier-onboarding", "needs_info", {"MISSING_TAX_DOCUMENT"}, "procurement"),
    ("purchase", "Check purchase request PR-3002 using the sample policy. Is there enough budget and which approval role is required?", "review-purchase-request", "hold", {"BUDGET_EXCEEDED"}, "budget_owner"),
]


@asynccontextmanager
async def test_service():
    """Explicit evaluation-only process ownership; main.py never starts a server."""
    root = Path(__file__).resolve().parents[1]
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    directory = root / "runs" / ("eval-service-" + str(uuid4()))
    directory.mkdir(parents=True)
    interpreter = root / "mcp/.venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    with (directory / "server.log").open("w", encoding="utf-8") as log:
        process = subprocess.Popen(
            [str(interpreter), "-m", "business_data_mcp.server", "--port", str(port)],
            cwd=root, stdout=log, stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
        )
        url = f"http://127.0.0.1:{port}/sse"
        try:
            deadline = time.monotonic() + 25
            while True:
                if process.poll() is not None or time.monotonic() > deadline:
                    raise RuntimeError("Evaluation service failed to start; inspect its local server.log.")
                try:
                    async with connect_business_data(url, "DEMO-CO", connect_timeout=.3, request_timeout=1, sse_read_timeout=2):
                        break
                except MCPClientError:
                    await asyncio.sleep(.1)
            yield url
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)


async def evaluate(args):
    settings = load_settings(mcp_url=args.mcp_url)
    settings.require_llm()
    report = {"executed_at": datetime.now(UTC).isoformat(), "provider": settings.llm_provider,
              "model": settings.llm_model, "repeats": args.repeats, "runs": []}
    for trial in range(args.repeats):
        if args.edges_only:
            break
        for name, request, skill, status, codes, owner in CASES:
            if args.case and name != args.case:
                continue
            entry = {"case": name, "trial": trial + 1}
            try:
                result = await run(settings, company_id=args.company_id, request=request)
                path = save_result(result)
                correct = (result["response_type"] == "review" and result["skill_name"] == skill
                           and result["result"]["status"] == status and result["result"]["next_owner"] == owner
                           and {item["code"] for item in result["result"]["findings"]} == codes)
                if name == "purchase":
                    correct = correct and result["result"]["required_approver_role"] == "finance_director"
                entry.update(passed=correct, audit_file=str(path.relative_to(Path(__file__).resolve().parents[1])),
                             duration_seconds=result["audit"]["duration_seconds"], model_usage=result["audit"]["model_usage"])
            except Exception as error:
                entry.update(passed=False, error_type=type(error).__name__, message=str(error) if isinstance(error, (ConfigurationError, MCPClientError)) else "Execution failed.")
            report["runs"].append(entry)
            print(json.dumps({key: value for key, value in entry.items() if key != "model_usage"}), flush=True)
    if args.edge_cases:
        edges = [
            ("other-invoice", "Review invoice INV-2005 for supplier SUP-018 using the sample policy.", "review", "ready_for_review"),
            ("missing-invoice", "Review invoice INV-UNKNOWN-9342 for supplier SUP-018 using the sample policy.", "lookup_issue", "not_found"),
            ("ambiguous-invoice", "Review invoice INV-1042 using the sample policy.", "lookup_issue", "ambiguous"),
            ("unclear-request", "Review this supplier.", "clarification", None),
            ("unsupported-request", "Give me a pancake recipe.", "unsupported", None),
        ]
        for name, request, response_type, expected in edges:
            entry = {"case": name, "trial": 1}
            try:
                result = await run(settings, company_id=args.company_id, request=request)
                path = save_result(result)
                correct = result["response_type"] == response_type
                if response_type == "review":
                    correct = correct and result["result"]["status"] == expected
                elif response_type == "lookup_issue":
                    correct = correct and result["result"]["lookup_status"] == expected
                entry.update(passed=correct, audit_file=str(path.relative_to(Path(__file__).resolve().parents[1])),
                             duration_seconds=result["audit"]["duration_seconds"], model_usage=result["audit"]["model_usage"])
            except Exception as error:
                entry.update(passed=False, error_type=type(error).__name__, message=str(error) if isinstance(error, (ConfigurationError, MCPClientError)) else "Execution failed.")
            report["runs"].append(entry)
            print(json.dumps({key: value for key, value in entry.items() if key != "model_usage"}), flush=True)
    report["passed"] = bool(report["runs"]) and all(item["passed"] for item in report["runs"])
    output = Path(args.report).resolve()
    allowed = Path(__file__).resolve().parents[1] / "runs"
    if not output.is_relative_to(allowed):
        raise ValueError("Evaluation report must be inside runs/.")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return 0 if report["passed"] else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mcp-url")
    parser.add_argument("--start-test-server", action="store_true", help="Explicitly own a temporary SSE test service for this evaluation only.")
    parser.add_argument("--edge-cases", action="store_true", help="Also evaluate alternate, missing and ambiguous IDs, clarification and unsupported requests.")
    parser.add_argument("--edges-only", action="store_true", help="Only repeat the edge-case set.")
    parser.add_argument("--company-id", default="DEMO-CO")
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--case", choices=[item[0] for item in CASES])
    parser.add_argument("--report", default="runs/agent-evaluation.json")
    args = parser.parse_args()
    if args.edges_only:
        args.edge_cases = True
    if not 1 <= args.repeats <= 3:
        parser.error("--repeats must be between 1 and 3.")
    if args.start_test_server and args.mcp_url:
        parser.error("Choose either --start-test-server or --mcp-url.")

    async def execute():
        if args.start_test_server:
            async with test_service() as url:
                args.mcp_url = url
                return await evaluate(args)
        return await evaluate(args)

    return asyncio.run(execute())


if __name__ == "__main__":
    raise SystemExit(main())
