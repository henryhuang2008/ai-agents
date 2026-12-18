from __future__ import annotations

import argparse
import json
import sys

from pydantic import ValidationError

from .infrastructure.deepseek import MissingAPIKeyError
from .infrastructure.paths import PROJECT_ROOT
from .application.references import (
    build_reference,
)
from .application.reporting import generate_report
from .application.runner import run_method
from .workflows.registry import METHODS


def make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cot-patterns",
        description="Run local synthetic reasoning-pattern demonstrations.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("build-reference", "run", "report"):
        sub = commands.add_parser(name)
        sub.add_argument("--case", required=True, choices=sorted(METHODS))
        sub.add_argument("--fixture", default="v1")
        if name == "run":
            sub.add_argument("--method", required=True)
        if name == "report":
            sub.add_argument("--run-id", action="append", default=[])
    return parser


def dispatch(args: argparse.Namespace):
    if args.command == "build-reference":
        return build_reference(args.case, args.fixture)
    if args.command == "run":
        return run_method(args.case, args.fixture, args.method)
    return generate_report(args.case, args.fixture, args.run_id)


def main(argv: list[str] | None = None) -> int:
    args = make_parser().parse_args(argv)
    try:
        path = dispatch(args)
        action = {
            "build-reference": "Reference",
            "run": "Run record",
            "report": "Report",
        }[args.command]
        print(f"{action} written: {path.relative_to(PROJECT_ROOT)}")
    except MissingAPIKeyError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except (OSError, ValueError, ValidationError, json.JSONDecodeError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
