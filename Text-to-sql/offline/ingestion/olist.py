"""Profile and load the eight Olist source tables into the local database."""

import codecs
import hashlib
import json
from pathlib import Path
import zipfile

import psycopg

DB_NAME = "commerce_analytics"
DATASET = "https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce"
DATASET_VERSION = 2
DATASET_LICENSE = "CC BY-NC-SA 4.0"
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
PRODUCT_INTEGERS = (
    "product_name_lenght", "product_description_lenght", "product_photos_qty",
    "product_weight_g", "product_length_cm", "product_height_cm", "product_width_cm",
)
MONEY_FIELDS = {
    "order_items": ("price", "freight_value"),
    "order_payments": ("payment_value",),
}
TIMESTAMP_FIELDS = {
    "orders": (
        "order_purchase_timestamp", "order_approved_at", "order_delivered_carrier_date",
        "order_delivered_customer_date", "order_estimated_delivery_date",
    ),
    "order_items": ("shipping_limit_date",),
    "order_reviews": ("review_creation_date", "review_answer_timestamp"),
}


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

    scale_violations = {}
    for name in PRODUCT_INTEGERS if table == "products" else MONEY_FIELDS.get(table, ()):
        column = sql.Identifier(name)
        scale = 0 if table == "products" else 2
        unexpected_precision = db.execute(
            sql.SQL("SELECT count(*) FROM {} WHERE {} <> round({}, %s)")
            .format(temporary, column, column), (scale,)
        ).fetchone()[0]
        scale_violations[name] = unexpected_precision
        if unexpected_precision:
            raise ValueError(f"{table}.{name} has {unexpected_precision} values beyond scale {scale}.")

    timestamp_ranges = {}
    for name in TIMESTAMP_FIELDS.get(table, ()):
        field = sql.Identifier(name)
        earliest, latest = db.execute(
            sql.SQL("SELECT min({}), max({}) FROM {}").format(field, field, temporary)
        ).fetchone()
        timestamp_ranges[name] = [value.isoformat() if value else None for value in (earliest, latest)]

    return {
        "rows": count,
        "nulls_by_column": dict(zip(columns, null_counts, strict=True)),
        "null_key_rows": null_keys,
        "duplicate_key_rows": duplicate_rows,
        "numeric_scale_violations": scale_violations,
        "timestamp_ranges": timestamp_ranges,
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


def load(archive_path: Path, ingestion_dsn: str, report_path: Path) -> dict:
    from psycopg import sql

    with archive_path.open("rb") as file:
        archive_digest = hashlib.file_digest(file, "sha256").hexdigest()
    report = {
        "dataset": DATASET,
        "dataset_version": DATASET_VERSION,
        "dataset_license": DATASET_LICENSE,
        "archive_file": archive_path.name,
        "archive_sha256": archive_digest,
        "database": DB_NAME,
        "tables": {},
    }
    report_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_output = report_path.with_suffix(".tmp")
    with zipfile.ZipFile(archive_path) as archive, psycopg.connect(ingestion_dsn, connect_timeout=10) as db:
        if db.info.dbname != DB_NAME or db.info.user != "olist_loader":
            raise ValueError("The Olist load requires the dedicated commerce_analytics loader login.")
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
        temporary_output.replace(report_path)
    total = sum(table["loaded_rows"] for table in report["tables"].values())
    print(f"Loaded and reconciled {total:,} rows across {len(TABLES)} tables. See {report_path}.")
    return report



