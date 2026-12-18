"""Refresh Stage 2 metadata using the restricted PostgreSQL catalog login."""

from pathlib import Path

import psycopg

from .postgres import inspect_database
from .publication import publish_prepared
from .snapshot import catalog_content, read_settings


REFRESH_LOCK = 70118


def refresh_catalog(
    catalog_dsn: str, policy_path: Path, business_path: Path, private_dir: Path, shared_dir: Path,
) -> dict:
    if not catalog_dsn:
        raise ValueError("OFFLINE_CATALOG_DSN is missing. Complete Stage 1 first.")
    with psycopg.connect(
        catalog_dsn, connect_timeout=10, autocommit=True,
        options="-c search_path=pg_catalog -c statement_timeout=10000",
    ) as db:
        if db.info.user != "olist_catalog" or db.info.dbname != "commerce_analytics":
            raise ValueError("Use the dedicated commerce_analytics catalog login for the local pilot.")

        db.execute("SELECT pg_catalog.pg_advisory_lock(%s)", (REFRESH_LOCK,))
        policy, business = read_settings(policy_path, business_path)
        with db.transaction():
            db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            inspection = inspect_database(db, policy)
            content = catalog_content(inspection, policy, business)
        return publish_prepared(private_dir, shared_dir, content)
