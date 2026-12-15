"""Refresh the local schema catalog or print metadata for a trusted access profile."""

import argparse
import json
import os
import sys
from pathlib import Path

import psycopg
import yaml
from dotenv import load_dotenv

from .postgres import inspect_database
from .snapshot import authorized_context, catalog_content, publish, read_settings, read_snapshot

REFRESH_LOCK = 70118


def connect_catalog():
    password = os.environ.get("OLIST_CATALOG_PASSWORD")
    if not password:
        raise ValueError("OLIST_CATALOG_PASSWORD is missing. Complete Stage 1 first.")
    return psycopg.connect(
        host="127.0.0.1",
        port=os.environ.get("OLIST_POSTGRES_PORT", "15432"),
        dbname="commerce_analytics",
        user="olist_catalog",
        password=password,
        connect_timeout=5,
        options="-c search_path=pg_catalog -c statement_timeout=10000",
        autocommit=True,
    )


def load_current_content(db, root):
    policy, business = read_settings(
        root / "configs" / "catalog-policy.yaml",
        root / "configs" / "business" / "olist.yaml",
    )
    with db.transaction():
        db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
        return catalog_content(inspect_database(db, policy), policy, business)


def summary(snapshot):
    content = snapshot["content"]
    return {
        "version": snapshot["version"],
        "previous_version": snapshot["previous_version"],
        "checked_at": snapshot["checked_at"],
        "published_at": snapshot["published_at"],
        "objects": len(content["objects"]),
        "relationships": len(content["relationships"]),
        "eligible_objects": {name: sorted(items) for name, items in content["eligible"].items()},
        "changes": snapshot["changes"],
        "diagnostics": content["diagnostics"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--directory", type=Path, help="snapshot directory; defaults to data/catalog")
    commands = parser.add_subparsers(dest="command", required=True)
    refresh = commands.add_parser("refresh", help="inspect and publish a catalog snapshot")
    refresh.add_argument("--with-indexes", action="store_true", help="prepare Bailian indexes before publishing")
    commands.add_parser("status", help="print the current internal catalog summary")
    context = commands.add_parser("context", help="print filtered context after a live access check")
    context.add_argument("--profile", required=True)
    args = parser.parse_args()

    root = Path.cwd()
    directory = args.directory or root / "data" / "catalog"
    if args.command == "status":
        result = summary(read_snapshot(directory))
    else:
        load_dotenv(root / ".env")
        if args.command == "refresh":
            from text_to_sql.grounding.__main__ import get_grounder

            from .refresh import refresh_catalog

            indexer = get_grounder(root) if args.with_indexes else None
            result = refresh_catalog(root, directory=directory, index_builder=indexer)
        else:
            with connect_catalog() as db:
                snapshot = read_snapshot(directory)
                result = authorized_context(snapshot, load_current_content(db, root), args.profile)
    print(json.dumps(result, ensure_ascii=True, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError, TypeError, yaml.YAMLError, psycopg.Error) as error:
        sys.exit(str(error))
