"""Explicit live verification: uv run python scripts/verify_live.py."""

import runpy
from pathlib import Path


def main():
    namespace = runpy.run_path(str(Path(__file__).with_name("evaluate.py")))
    report = namespace["evaluate_live"]()
    return 0 if all(item["status"] == "complete" for item in report["checks"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
