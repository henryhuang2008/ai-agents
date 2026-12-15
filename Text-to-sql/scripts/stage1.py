"""Manage the dedicated local Olist database."""

import argparse
import codecs
import hashlib
import json
import os
import secrets
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = ROOT / ".env"
DB_NAME = "commerce_analytics"
ROLES = {
    "olist_admin": "OLIST_ADMIN_PASSWORD",
    "olist_loader": "OLIST_LOADER_PASSWORD",
    "olist_catalog": "OLIST_CATALOG_PASSWORD",
    "olist_sales": "OLIST_SALES_PASSWORD",
    "olist_delivery": "OLIST_DELIVERY_PASSWORD",
}
DATASET = "https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce"
TABLES = {
    "category_translations": "product_category_name_translation.csv",
    **{
        table: f"olist_{table}_dataset.csv"
        for table in (
            "customers", "products", "sellers", "orders", "order_items",
            "order_payments", "order_reviews",
        )
    },
}
KEYS = {
    "category_translations": ("product_category_name",),
    "customers": ("customer_id",),
    "products": ("product_id",),
    "sellers": ("seller_id",),
    "orders": ("order_id",),
    "order_items": ("order_id", "order_item_id"),
    "order_payments": ("order_id", "payment_sequential"),
    "order_reviews": ("source_row_id",),
}
RELATIONSHIPS = (
    ("orders", "customer_id", "customers", "customer_id", True),
    ("order_items", "order_id", "orders", "order_id", True),
    ("order_items", "product_id", "products", "product_id", True),
    ("order_items", "seller_id", "sellers", "seller_id", True),
    ("order_payments", "order_id", "orders", "order_id", True),
    ("order_reviews", "order_id", "orders", "order_id", False),
    ("products", "product_category_name", "category_translations", "product_category_name", False),
)
SALES_VIEWS = ("sales_items", "sales_customer_repeat_yearly")
DELIVERY_VIEWS = ("delivery_orders", "seller_delivery_orders")
PRODUCT_INTEGERS = (
    "product_name_lenght", "product_description_lenght", "product_photos_qty",
    "product_weight_g", "product_length_cm", "product_height_cm", "product_width_cm",
)
MONEY_FIELDS = {
    "order_items": ("price", "freight_value"),
    "order_payments": ("payment_value",),
}


def init_env():
    template = (ROOT / ".env.example").read_text(encoding="utf-8")
    for variable in ROLES.values():
        template = template.replace(f"{variable}=\n", f"{variable}={secrets.token_urlsafe(32)}\n")
    with ENV_FILE.open("x", encoding="utf-8") as file:
        file.write(template)
    print("Created .env with distinct local PostgreSQL passwords.")


def connection(role):
    import psycopg

    variable = ROLES[role]
    password = os.environ.get(variable)
    if not password:
        raise ValueError(f"Missing {variable}. Run init-env or supply local credentials.")
    return psycopg.connect(
        host="127.0.0.1",
        port=os.environ.get("OLIST_POSTGRES_PORT", "15432"),
        dbname=DB_NAME,
        user=role,
        password=password,
        connect_timeout=5,
    )


def bootstrap():
    from psycopg import sql

    settings = {role: os.environ.get(key) for role, key in ROLES.items()}
    if any(not password for password in settings.values()):
        raise ValueError("Set all five local PostgreSQL passwords before bootstrapping.")
    if len(set(settings.values())) != len(settings):
        raise ValueError("Use distinct passwords for the five PostgreSQL logins.")

    with connection("olist_admin") as db:
        version = db.info.server_version
        if not 170000 <= version < 180000:
            raise ValueError(f"Stage 1 expects PostgreSQL 17. Server reported {version}.")
        db.execute((ROOT / "migrations" / "001_olist.sql").read_text(encoding="utf-8"))
        for role in (name for name in ROLES if name != "olist_admin"):
            identifier = sql.Identifier(role)
            if not db.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role,)).fetchone():
                db.execute(sql.SQL("CREATE ROLE {}").format(identifier))
            db.execute(
                sql.SQL(
                    "ALTER ROLE {} WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE "
                    "NOREPLICATION NOBYPASSRLS NOINHERIT PASSWORD {}"
                ).format(identifier, sql.Literal(settings[role]))
            )

        db.execute("""
            REVOKE CONNECT, TEMPORARY ON DATABASE commerce_analytics FROM PUBLIC;
            REVOKE ALL ON SCHEMA public FROM PUBLIC;
            GRANT CONNECT ON DATABASE commerce_analytics
                TO olist_loader, olist_catalog, olist_sales, olist_delivery;
            GRANT TEMPORARY ON DATABASE commerce_analytics TO olist_loader;
            GRANT USAGE ON SCHEMA commerce TO olist_loader;
            GRANT SELECT, INSERT, TRUNCATE ON ALL TABLES IN SCHEMA commerce TO olist_loader;
            GRANT USAGE ON SCHEMA analytics TO olist_catalog, olist_sales, olist_delivery;
            GRANT SELECT ON analytics.sales_items, analytics.sales_customer_repeat_yearly
                TO olist_sales;
            GRANT SELECT ON analytics.delivery_orders, analytics.seller_delivery_orders
                TO olist_delivery;
        """)
        for role in ("olist_catalog", "olist_sales", "olist_delivery"):
            db.execute(
                sql.SQL("ALTER ROLE {} IN DATABASE commerce_analytics "
                        "SET default_transaction_read_only = on").format(sql.Identifier(role))
            )
            db.execute(
                sql.SQL("ALTER ROLE {} IN DATABASE commerce_analytics "
                        "SET search_path TO pg_catalog, analytics").format(sql.Identifier(role))
            )
    print(f"Bootstrapped {DB_NAME} on PostgreSQL {version // 10000}.{version % 10000}.")


def stage_table(db, archive, table, filename):
    from psycopg import sql

    temporary = sql.Identifier(f"stage_{table}")
    source = sql.Identifier("commerce", table)
    db.execute(
        sql.SQL("CREATE TEMP TABLE {} ON COMMIT DROP AS SELECT * FROM {} WITH NO DATA")
        .format(temporary, source)
    )
    columns = [column.name for column in db.execute(
        sql.SQL("SELECT * FROM {} LIMIT 0").format(temporary)
    ).description]

    if table == "order_reviews":
        db.execute(sql.SQL("ALTER TABLE {} DROP COLUMN source_row_id, "
                           "ADD COLUMN review_source_row bigint GENERATED ALWAYS AS IDENTITY")
                   .format(temporary))
        columns.remove("source_row_id")
    numeric_fields = PRODUCT_INTEGERS if table == "products" else MONEY_FIELDS.get(table, ())
    for column in numeric_fields:
        db.execute(sql.SQL("ALTER TABLE {} ALTER COLUMN {} TYPE numeric")
                   .format(temporary, sql.Identifier(column)))

    copy_command = sql.SQL("COPY {} ({}) FROM STDIN WITH (FORMAT csv, HEADER MATCH)").format(
        temporary, sql.SQL(", ").join(map(sql.Identifier, columns))
    )
    digest = hashlib.sha256()
    with archive.open(filename) as source_file, db.cursor().copy(copy_command) as copy:
        first_chunk = source_file.read(1024 * 1024)
        digest.update(first_chunk)
        copy.write(first_chunk.removeprefix(codecs.BOM_UTF8))
        while chunk := source_file.read(1024 * 1024):
            digest.update(chunk)
            copy.write(chunk)
    if table == "order_reviews":
        db.execute(sql.SQL("ALTER TABLE {} RENAME COLUMN review_source_row TO source_row_id")
                   .format(temporary))
        columns.append("source_row_id")

    return columns, digest.hexdigest()


def profile_table(db, table, columns):
    from psycopg import sql

    temporary = sql.Identifier(f"stage_{table}")
    key = sql.SQL(", ").join(map(sql.Identifier, KEYS[table]))
    any_null = sql.SQL(" OR ").join(
        sql.SQL("{} IS NULL").format(sql.Identifier(name)) for name in KEYS[table]
    )
    null_checks = sql.SQL(", ").join(
        sql.SQL("count(*) FILTER (WHERE {} IS NULL)").format(sql.Identifier(name))
        for name in columns
    )
    count, *null_counts = db.execute(
        sql.SQL("SELECT count(*), {} FROM {}").format(null_checks, temporary)
    ).fetchone()
    null_keys = db.execute(
        sql.SQL("SELECT count(*) FROM {} WHERE {}").format(temporary, any_null)
    ).fetchone()[0]
    duplicate_rows = db.execute(
        sql.SQL("SELECT coalesce(sum(frequency - 1), 0)::bigint FROM "
                "(SELECT count(*) AS frequency FROM {} GROUP BY {}) AS grouped")
        .format(temporary, key)
    ).fetchone()[0]
    if null_keys or duplicate_rows:
        raise ValueError(f"Invalid key in {table}: {null_keys} null, {duplicate_rows} duplicate rows.")

    for name in PRODUCT_INTEGERS if table == "products" else MONEY_FIELDS.get(table, ()):
        column = sql.Identifier(name)
        scale = 0 if table == "products" else 2
        unexpected_precision = db.execute(
            sql.SQL("SELECT count(*) FROM {} WHERE {} <> round({}, %s)")
            .format(temporary, column, column), (scale,)
        ).fetchone()[0]
        if unexpected_precision:
            raise ValueError(f"{table}.{name} has {unexpected_precision} values beyond scale {scale}.")

    return {
        "rows": count,
        "nulls_by_column": dict(zip(columns, null_counts, strict=True)),
        "null_key_rows": null_keys,
        "duplicate_key_rows": duplicate_rows,
    }


def profile_relationships(db):
    from psycopg import sql

    findings = {}
    for child, fk, parent, pk, required in RELATIONSHIPS:
        child_column = sql.Identifier("child", fk)
        parent_column = sql.Identifier("parent", pk)
        count = db.execute(
            sql.SQL("SELECT count(*) FROM {} AS child LEFT JOIN {} AS parent ON {} = {} "
                    "WHERE {} IS NOT NULL AND {} IS NULL")
            .format(sql.Identifier(f"stage_{child}"), sql.Identifier(f"stage_{parent}"),
                    child_column, parent_column, child_column, parent_column)
        ).fetchone()[0]
        label = f"{child}.{fk} -> {parent}.{pk}"
        findings[label] = {"orphans": count, "foreign_key_enforced": required}
        if required and count:
            raise ValueError(f"{count} orphan rows in required relationship {label}.")
    return findings


def load(archive_path):
    from psycopg import sql

    with archive_path.open("rb") as file:
        archive_digest = hashlib.file_digest(file, "sha256").hexdigest()
    report = {
        "dataset": DATASET,
        "archive_file": archive_path.name,
        "archive_sha256": archive_digest,
        "database": DB_NAME,
        "tables": {},
    }
    output = ROOT / "reports" / "olist-ingestion.json"
    temporary_output = output.with_suffix(".tmp")
    with zipfile.ZipFile(archive_path) as archive, connection("olist_loader") as db:
        missing = set(TABLES.values()) - set(archive.namelist())
        if missing:
            raise ValueError("Missing required CSVs: " + ", ".join(sorted(missing)))
        # Keep this session lock through report publication so overlapping loads stay ordered.
        db.execute("SELECT pg_advisory_lock(70117)")
        ready = {}
        for table, filename in TABLES.items():
            columns, digest = stage_table(db, archive, table, filename)
            profile = profile_table(db, table, columns)
            if not profile["rows"]:
                raise ValueError(f"The source table {table} is empty.")
            report["tables"][table] = {"file": filename, "sha256": digest, **profile}
            ready[table] = columns

        report["relationships"] = profile_relationships(db)
        earliest, latest = db.execute(
            "SELECT min(order_purchase_timestamp), max(order_purchase_timestamp) FROM stage_orders"
        ).fetchone()
        report["purchase_timestamp_range"] = [earliest.isoformat(), latest.isoformat()]
        report["repeated_review_id_rows"] = db.execute(
            "SELECT count(*) - count(DISTINCT review_id) FROM stage_order_reviews"
        ).fetchone()[0]
        report["extra_reviews_per_order"] = db.execute(
            "SELECT count(*) - count(DISTINCT order_id) FROM stage_order_reviews"
        ).fetchone()[0]

        targets = {table: sql.Identifier("commerce", table) for table in TABLES}
        db.execute(sql.SQL("TRUNCATE TABLE {}").format(sql.SQL(", ").join(targets.values())))
        for table, columns in ready.items():
            fields = sql.SQL(", ").join(map(sql.Identifier, columns))
            db.execute(sql.SQL("INSERT INTO {} ({}) SELECT {} FROM {}")
                       .format(targets[table], fields, fields, sql.Identifier(f"stage_{table}")))
            loaded = db.execute(sql.SQL("SELECT count(*) FROM {}").format(targets[table])).fetchone()[0]
            if loaded != report["tables"][table]["rows"]:
                raise ValueError(f"Row count mismatch for {table}.")
            report["tables"][table]["loaded_rows"] = loaded

        temporary_output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        db.commit()
        temporary_output.replace(output)
    total = sum(table["loaded_rows"] for table in report["tables"].values())
    print(f"Loaded and reconciled {total:,} rows across {len(TABLES)} tables. See {output.relative_to(ROOT)}.")


def check_restricted(role, allowed, denied):
    from psycopg import errors, sql

    with connection(role) as db:
        if db.execute("SHOW transaction_read_only").fetchone()[0] != "on":
            raise RuntimeError(f"{role} lacks the expected read-only transaction default.")
        for view in allowed:
            result = db.execute(sql.SQL("SELECT 1 FROM {} LIMIT 1")
                                .format(sql.Identifier("analytics", view))).fetchone()
            if result is None:
                raise RuntimeError(f"{role} could read {view} but the view is empty.")
            can_write = db.execute(
                "SELECT has_table_privilege(%s, 'INSERT, UPDATE, DELETE, TRUNCATE')",
                (f"analytics.{view}",),
            ).fetchone()[0]
            if can_write:
                raise RuntimeError(f"{role} has a write grant on {view}.")
    for statement in denied:
        # Read-write transactions separate grant checks from the read-only default.
        with connection(role) as db:
            db.execute("SET TRANSACTION READ WRITE")
            try:
                db.execute(statement)
            except errors.InsufficientPrivilege:
                continue
            db.rollback()
            raise RuntimeError(f"Unexpected privilege for {role}: {statement}")
    print(f"Verified {role}: {len(allowed)} populated views and {len(denied)} denied operations.")


def verify():
    common = [
        "SELECT 1 FROM commerce.customers LIMIT 1",
        "SELECT 1 FROM commerce.order_payments LIMIT 1",
        "SELECT 1 FROM commerce.order_reviews LIMIT 1",
        "UPDATE commerce.orders SET order_status = 'delivered' WHERE false",
        "CREATE TABLE analytics.stage1_permission_check (id int)",
        "CREATE TEMP TABLE stage1_permission_check (id int)",
    ]
    for role, allowed, other in (
        ("olist_sales", SALES_VIEWS, DELIVERY_VIEWS),
        ("olist_delivery", DELIVERY_VIEWS, SALES_VIEWS),
    ):
        denied = common + [f"SELECT 1 FROM analytics.{view} LIMIT 1" for view in other]
        check_restricted(role, allowed, denied)

    with connection("olist_catalog") as db:
        visible = db.execute("""
            SELECT count(*) FROM pg_catalog.pg_class AS relation
            JOIN pg_catalog.pg_namespace AS namespace ON namespace.oid = relation.relnamespace
            WHERE namespace.nspname = 'analytics' AND relation.relkind = 'v'
        """).fetchone()[0]
        if visible < len(SALES_VIEWS) + len(DELIVERY_VIEWS):
            raise RuntimeError("Catalog role could not inspect every reporting view.")
    check_restricted("olist_catalog", (), common + [
        f"SELECT 1 FROM analytics.{view} LIMIT 1" for view in SALES_VIEWS + DELIVERY_VIEWS
    ])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("init-env")
    bootstrap_parser = actions.add_parser("bootstrap")
    bootstrap_parser.add_argument("--refresh-catalog", action="store_true",
                                  help="publish structural metadata after database changes commit")
    load_parser = actions.add_parser("load", help="replace data in the dedicated local Olist database")
    load_parser.add_argument("--archive", type=Path, default=ROOT / "data" / "raw" / "olist-v2.zip")
    actions.add_parser("verify")
    args = parser.parse_args()
    if args.action == "init-env":
        init_env()
        return

    from dotenv import load_dotenv

    load_dotenv(ENV_FILE)
    if args.action == "load":
        load(args.archive)
    elif args.action == "bootstrap":
        bootstrap()
        if args.refresh_catalog:
            from text_to_sql.catalog.refresh import refresh_catalog

            summary = refresh_catalog(ROOT)
            print(f"Published catalog {summary['version']}.")
    else:
        verify()


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError) as error:
        sys.exit(str(error))
