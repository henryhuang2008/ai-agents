"""Verify current PostgreSQL structure and access using the selected analyst login."""

import psycopg
from psycopg.rows import dict_row
from math import ceil

from settings import OnlineSettings
from .artifacts import PublishedCatalog, fingerprint


PROFILE_ROLES = {"sales": "olist_sales", "delivery": "olist_delivery"}


class AccessCheckError(RuntimeError):
    """Current database access could not be established safely."""

OBJECTS_SQL = """
    SELECT pg_catalog.format('%%I.%%I', n.nspname, c.relname) AS id,
           n.nspname AS schema_name, c.relname AS name, c.oid,
           CASE c.relkind WHEN 'r' THEN 'table' WHEN 'p' THEN 'partitioned_table'
                WHEN 'v' THEN 'view' WHEN 'm' THEN 'materialized_view'
                WHEN 'f' THEN 'foreign_table' END AS kind,
           pg_catalog.obj_description(c.oid, 'pg_class') AS comment,
           CASE WHEN c.relkind IN ('v', 'm') THEN pg_catalog.pg_get_viewdef(c.oid) END
                AS view_definition,
           COALESCE((
               SELECT jsonb_agg(jsonb_build_object(
                   'name', a.attname, 'position', a.attnum,
                   'type', pg_catalog.format_type(a.atttypid, a.atttypmod),
                   'nullable', NOT (a.attnotnull OR t.typnotnull),
                   'comment', pg_catalog.col_description(c.oid, a.attnum))
                   ORDER BY a.attnum)
               FROM pg_catalog.pg_attribute AS a
               JOIN pg_catalog.pg_type AS t ON t.oid = a.atttypid
               WHERE a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped
           ), '[]'::jsonb) AS columns
    FROM pg_catalog.pg_class AS c
    JOIN pg_catalog.pg_namespace AS n ON n.oid = c.relnamespace
    WHERE pg_catalog.format('%%I.%%I', n.nspname, c.relname) = ANY(%s::text[]) AND c.relkind IN ('r', 'p', 'v', 'm', 'f')
    ORDER BY n.nspname, c.relname
"""

CONSTRAINTS_SQL = """
    SELECT pg_catalog.format('%%I.%%I', n.nspname, c.relname) AS object_id,
           k.conname AS constraint_name,
           k.contype AS kind, k.convalidated AS validated,
           CASE WHEN pc.oid IS NOT NULL THEN pg_catalog.format('%%I.%%I', pn.nspname, pc.relname) END AS target_id,
           ARRAY(
               SELECT a.attname FROM unnest(k.conkey) WITH ORDINALITY AS key(attnum, seq)
               JOIN pg_catalog.pg_attribute AS a
                   ON a.attrelid = k.conrelid AND a.attnum = key.attnum
               ORDER BY key.seq
           ) AS columns,
           ARRAY(
               SELECT a.attname FROM unnest(k.confkey) WITH ORDINALITY AS key(attnum, seq)
               JOIN pg_catalog.pg_attribute AS a
                   ON a.attrelid = k.confrelid AND a.attnum = key.attnum
               ORDER BY key.seq
           ) AS target_columns
    FROM pg_catalog.pg_constraint AS k
    JOIN pg_catalog.pg_class AS c ON c.oid = k.conrelid
    JOIN pg_catalog.pg_namespace AS n ON n.oid = c.relnamespace
    LEFT JOIN pg_catalog.pg_class AS pc ON pc.oid = k.confrelid
    LEFT JOIN pg_catalog.pg_namespace AS pn ON pn.oid = pc.relnamespace
    WHERE pg_catalog.format('%%I.%%I', n.nspname, c.relname) = ANY(%s::text[]) AND k.contype IN ('p', 'u', 'f')
    ORDER BY n.nspname, c.relname, k.conname
"""

ACCESS_SQL = """
    SELECT pg_catalog.format('%%I.%%I', n.nspname, c.relname) AS object_id,
           array_agg(a.attname ORDER BY a.attnum) AS readable_columns
    FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
    JOIN pg_catalog.pg_attribute a ON a.attrelid = c.oid
    WHERE pg_catalog.format('%%I.%%I', n.nspname, c.relname) = ANY(%s::text[])
      AND a.attnum > 0 AND NOT a.attisdropped
      AND pg_catalog.has_database_privilege(current_user, current_database(), 'CONNECT')
      AND pg_catalog.has_schema_privilege(current_user, n.oid, 'USAGE')
      AND pg_catalog.has_column_privilege(current_user, c.oid, a.attnum, 'SELECT')
    GROUP BY n.nspname, c.relname ORDER BY n.nspname, c.relname
"""


def inspect_current(db, object_ids: list[str]) -> tuple[dict, dict]:
    """Read only candidate object metadata and effective current-role grants."""
    with db.cursor(row_factory=dict_row) as cursor:
        cursor.execute(OBJECTS_SQL, (object_ids,))
        objects = {row["id"]: {**row, "keys": [], "foreign_keys": []} for row in cursor}
        cursor.execute(CONSTRAINTS_SQL, (object_ids,))
        for row in cursor:
            obj = objects[row["object_id"]]
            if row["kind"] in ("p", "u"):
                obj["keys"].append({
                    "name": row["constraint_name"], "kind": "primary" if row["kind"] == "p" else "unique",
                    "columns": row["columns"], "validated": row["validated"],
                })
            else:
                obj["foreign_keys"].append({
                    "id": f"fk:{row['object_id']}:{row['constraint_name']}", "source": "foreign_key",
                    "from_object": row["object_id"], "from_columns": row["columns"],
                    "to_object": row["target_id"], "to_columns": row["target_columns"],
                    "cardinality": "many_to_one", "validated": row["validated"],
                })

        cursor.execute(ACCESS_SQL, (object_ids,))
        readable = {row["object_id"]: set(row["readable_columns"]) for row in cursor}
    return objects, readable


def filter_current_objects(context: dict, observed: dict, readable: dict) -> dict:
    """Withhold entire objects with changed structure or revoked approved columns."""
    eligible = {}
    withheld = 0
    for name, obj in context["objects"].items():
        approved = {column["name"] for column in obj["columns"]}
        if name in observed and fingerprint(observed[name]) == obj["source_fingerprint"] and approved <= readable.get(name, set()):
            eligible[name] = obj
        else:
            withheld += 1

    columns = {name: {column["name"] for column in obj["columns"]} for name, obj in eligible.items()}
    relationships = [
        edge for edge in context["relationships"]
        if set(edge["from_columns"]) <= columns.get(edge["from_object"], set())
        and set(edge["to_columns"]) <= columns.get(edge["to_object"], set())
    ]
    return {
        "objects": eligible, "relationships": relationships,
        "guidance": context["guidance"] if not withheld else [], "withheld_count": withheld,
    }


def authorize_profile(settings: OnlineSettings, published: PublishedCatalog, context: dict, *, timeout=10) -> dict:
    expected_role = PROFILE_ROLES.get(settings.profile)
    if not expected_role or context.get("database_role") != expected_role:
        raise AccessCheckError("The selected access profile has an inconsistent database role.")
    if not settings.query_dsn:
        raise AccessCheckError("The selected profile's PostgreSQL credentials are missing.")

    try:
        with psycopg.connect(settings.query_dsn, autocommit=True, connect_timeout=max(1, min(10, ceil(timeout))),
                             options=f"-c search_path=pg_catalog -c statement_timeout={max(1, min(10000, int(timeout * 1000)))}") as db:
            with db.transaction():
                db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
                identity = db.execute("SELECT current_user, session_user, current_database()").fetchone()
                if identity != (expected_role, expected_role, published.manifest.get("source_database")):
                    raise AccessCheckError("The PostgreSQL session does not match the selected catalog profile.")
                if db.execute("SHOW default_transaction_read_only").fetchone()[0] != "on":
                    raise AccessCheckError("The selected database role lacks the expected read-only default.")
                observed, readable = inspect_current(db, sorted(context["objects"]))
    except psycopg.Error:
        raise AccessCheckError("Unable to verify current PostgreSQL schema and permissions.") from None

    return filter_current_objects(context, observed, readable)


