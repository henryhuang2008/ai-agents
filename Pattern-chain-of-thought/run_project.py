"""Ask a question about saved company filings; run this file from your IDE.

Credentials, provider, and budget settings come from .env. Model requests are
paid and use the same cumulative budget as the experiment runner.
"""

import sys
from pathlib import Path
from uuid import uuid4

from cot_research.config import ConfigurationError, experiment_config
from cot_research.experiments.staged.workflow import execute_staged
from cot_research.experiments.question_report import report_from_file, write_question_report
from cot_research.llm.budget import BudgetExceeded, exclusive_run
from cot_research.llm.gateway import GatewayError, create_gateway
from cot_research.models import Question
from cot_research.storage import digest, read_json, write_json


# Edit these settings, then click Run Python File in your IDE.
TICKER = "MSFT"
QUESTION = "What was Microsoft's net cash from operating activities in fiscal year 2025?"

ROOT = Path(__file__).resolve().parent


def ask(question: str, ticker: str = TICKER) -> dict:
    """Answer a custom question using one company's evidence and four staged prompts.

    Loads prompts/staged/01-evidence.md through 04-answer.md. The calculation
    stage derives numeric output keys from the question and Python executes
    its plan. Custom answers have no benchmark reference score.
    """
    if not isinstance(question, str) or not question.strip():
        raise ConfigurationError("Write a non-empty question in QUESTION.")
    if not isinstance(ticker, str):
        raise ConfigurationError("TICKER must be a configured company symbol.")
    ticker = ticker.strip().upper()
    config = experiment_config(ROOT)
    if ticker not in {company["ticker"] for company in config["companies"]}:
        raise ConfigurationError("TICKER must be a configured company symbol.")

    packet_path = ROOT / "data/benchmark/packets" / f"{ticker}.json"
    if not packet_path.is_file():
        raise ConfigurationError(f"Saved evidence for {ticker} is missing. Prepare the dataset first.")
    packet = read_json(packet_path)
    custom_question = Question(
        id=f"question-{uuid4().hex}", ticker=ticker, split="development",
        family="interpretation", prompt=question.strip(), expected={},
        tolerance="0", period=packet["period"], unit=packet["unit"],
        required_evidence=[], reference_review="custom question; no reference answer",
    )

    with exclusive_run(ROOT):
        gateway, ledger = create_gateway(ROOT, config)
        try:
            fingerprint = digest({"question": question.strip(), "packet": packet, "config": config})
            record = execute_staged(
                question=custom_question, packet=packet, repetition=1, llm=gateway,
                config=config, freeze_hash=fingerprint, root=ROOT,
                mode="custom_question", infer_value_keys=True,
            )
            # The staged workflow already validates values, period, units, and citations.
            record.pop("evaluation")
            record.update(question=question.strip(),
                          benchmark_scored=False, input_hash=record.pop("freeze_hash"),
                          cumulative_upper_usd=str(ledger.total()))
            destination = ROOT / "results/answers" / f"{record['run_id']}.json"
            write_json(destination, record)
            report_path = write_question_report(destination.with_suffix(".md"), record)
            return {"status": record["status"], "answer": record.get("answer") if record["status"] == "completed" else None,
                    "error": record.get("error"), "saved_to": str(destination), "report_path": str(report_path)}
        finally:
            gateway.client.close()


def main() -> int:
    # Windows consoles may default to a codec that cannot print model output.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        print(f"Question: {QUESTION}", flush=True)
        print(f"Using saved filing evidence for {TICKER} (paid model requests)...", flush=True)
        print("Running staged prompts: evidence -> calculate -> verify -> answer", flush=True)
        result = ask(QUESTION, TICKER)
        if result["status"] != "completed":
            print(f"Stopped: {result['error'] or result['status']}", flush=True)
            print(f"Saved details: {result['saved_to']}", flush=True)
            print(f"Report with prompts: {result['report_path']}", flush=True)
            return 1

        answer = result["answer"]
        print(f"\nAnswer: {answer['answer']}", flush=True)
        if answer["values"]:
            print(f"Values ({answer['unit']}, {answer['period']}): {answer['values']}", flush=True)
        print(f"Sources: {', '.join(answer['citations'])}", flush=True)
        if answer["limitations"]:
            print(f"Limitations: {answer['limitations']}", flush=True)
        print(f"Saved answer: {result['saved_to']}", flush=True)
        print(f"Report with prompts: {result['report_path']}", flush=True)
        return 0
    except (ConfigurationError, BudgetExceeded, GatewayError) as exc:
        print(f"Stopped: {exc}", flush=True)
        return 1
    except (FileNotFoundError, KeyError, ValueError, OSError):
        print("Stopped: invalid or missing local data/configuration. See docs/getting-started.md.", flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
