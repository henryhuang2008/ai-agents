import argparse
import json
from pathlib import Path

from app.core.config import ROOT
from db.session import SessionLocal
from ingest.indexer import ingest_directory


def main() -> None:
    parser = argparse.ArgumentParser(description="Index Markdown runbooks into PostgreSQL")
    parser.add_argument("--source", type=Path, default=ROOT / "data/runbooks")
    parser.add_argument("--collection", default="company")
    parser.add_argument(
        "--prune",
        action="store_true",
        help="Remove missing documents in this collection after an error-free scan",
    )
    args = parser.parse_args()
    try:
        with SessionLocal.begin() as db:
            report = ingest_directory(db, args.source, collection=args.collection, prune=args.prune)
    except ValueError:
        print(json.dumps({"errors": ["Invalid collection; use a lowercase slug"]}))
        raise SystemExit(1) from None
    print(report.model_dump_json())
    if report.errors:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
