"""Run a Stage 4 proposal through validation and a restricted PostgreSQL session."""

import argparse
import json
import signal
import sys
from pathlib import Path
from threading import Event

import psycopg
import yaml
from dotenv import load_dotenv

from text_to_sql.generation.__main__ import ask
from text_to_sql.generation.contract import SQLProposal, unique_object

from .policy import QueryDenied
from .runner import ExecutionError, QueryLimits, compact_json, execute_proposal


def read_proposal(source):
    if source == "-":
        text = sys.stdin.read(65537)
    else:
        with Path(source).open(encoding="utf-8-sig") as stream:
            text = stream.read(65537)
    if len(text) > 65536:
        raise ValueError("The proposal exceeds the input size limit.")
    return json.loads(text, object_pairs_hook=unique_object)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", required=True, help="trusted local analyst profile")
    request = parser.add_mutually_exclusive_group(required=True)
    request.add_argument("--proposal", help="Stage 4 JSON file or - to read standard input")
    request.add_argument("--question")
    parser.add_argument("--catalog-only", action="store_true", help="use authorized catalog grounding for a question")
    parser.add_argument("--max-rows", type=int, default=200)
    args = parser.parse_args()
    if args.proposal is not None and args.catalog_only:
        parser.error("--catalog-only applies to --question")
    root = Path.cwd()
    load_dotenv(root / ".env")
    if args.question is not None:
        generated = ask(args.question, args.profile, root=root, catalog_only=args.catalog_only)
        if generated["status"] != "proposal":
            print(compact_json(generated))
            return int(generated["status"] == "failure")
    else:
        generated = read_proposal(args.proposal)

    if not isinstance(generated, dict):
        raise ValueError("The proposal must be a JSON object.")
    proposal = SQLProposal.model_validate({key: value for key, value in generated.items() if key != "trace"})
    interrupted = Event()
    previous_handler = signal.signal(signal.SIGINT, lambda *_: interrupted.set())
    try:
        result = execute_proposal(
            proposal, args.profile, root=root, limits=QueryLimits(max_rows=args.max_rows),
            cancel_event=interrupted,
        )
    finally:
        signal.signal(signal.SIGINT, previous_handler)
    print(compact_json(result))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except QueryDenied as error:
        print(compact_json({"status": "denied", "message": str(error)}))
        sys.exit(1)
    except ExecutionError as error:
        print(compact_json({"status": error.status, "message": str(error)}))
        sys.exit(130 if error.status == "cancelled" else 1)
    except (OSError, RuntimeError, ValueError, TypeError, KeyError, psycopg.Error, yaml.YAMLError):
        print(compact_json({"status": "failure", "message": "The proposal or local execution configuration is invalid."}))
        sys.exit(1)
