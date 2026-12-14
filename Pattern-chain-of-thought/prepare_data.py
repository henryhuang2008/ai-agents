"""Rebuild SEC data and evidence packets; run this file before run_project.py.

Downloads official SEC sources when the cache is missing. No LLM requests.
"""
from pathlib import Path

from cot_research.config import experiment_config
from cot_research.datasets.benchmark import build_benchmark
from cot_research.datasets.download import SECDownloader
from cot_research.datasets.extract import extract_case


ROOT = Path(__file__).resolve().parent


def main() -> None:
    config = experiment_config(ROOT)
    downloader = SECDownloader(ROOT)
    try:
        for company in config["companies"]:
            ticker = company["ticker"]
            print(f"Preparing SEC filings for {ticker}...", flush=True)
            downloader.company(company, config)
            case = extract_case(ROOT, ticker)
            print(f"{ticker}: extracted {len(case['rows'])} cash-flow rows.", flush=True)
    finally:
        downloader.client.close()

    summary = build_benchmark(ROOT, config)
    print(f"Ready: {summary['companies']} companies, {summary['questions']} benchmark questions.", flush=True)
    print("Evidence packets are in data/benchmark/packets/. Run run_project.py next.", flush=True)


if __name__ == "__main__":
    main()
