"""Read PostgreSQL structure and effective role privileges without reading table rows."""

from psycopg.rows import dict_row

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
    WHERE n.nspname = ANY(%s::text[]) AND c.relkind IN ('r', 'p', 'v', 'm', 'f')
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
    WHERE n.nspname = ANY(%s::text[]) AND k.contype IN ('p', 'u', 'f')
    ORDER BY n.nspname, c.relname, k.conname
"""

ACCESS_SQL = """
    SELECT r.rolname AS role_name, pg_catalog.format('%%I.%%I', n.nspname, c.relname) AS object_id,
           array_agg(a.attname ORDER BY a.attnum) AS readable_columns
    FROM pg_catalog.pg_roles AS r
    CROSS JOIN pg_catalog.pg_class AS c
    JOIN pg_catalog.pg_namespace AS n ON n.oid = c.relnamespace
    JOIN pg_catalog.pg_attribute AS a ON a.attrelid = c.oid
    WHERE r.rolname = ANY(%s::text[]) AND r.rolcanlogin
      AND n.nspname = ANY(%s::text[]) AND c.relkind IN ('r', 'p', 'v', 'm', 'f')
      AND a.attnum > 0 AND NOT a.attisdropped
      AND pg_catalog.has_database_privilege(r.oid, pg_catalog.current_database(), 'CONNECT')
      AND pg_catalog.has_schema_privilege(r.oid, n.oid, 'USAGE')
      AND pg_catalog.has_column_privilege(r.oid, c.oid, a.attnum, 'SELECT')
    GROUP BY r.rolname, n.nspname, c.relname
    ORDER BY r.rolname, n.nspname, c.relname
"""


def inspect_database(db, policy):
    schemas = policy["schemas"]
    roles = sorted({profile["database_role"] for profile in policy["profiles"].values()})
    with db.cursor(row_factory=dict_row) as cursor:
        cursor.execute("""
            SELECT n.nspname AS name, pg_catalog.obj_description(n.oid, 'pg_namespace') AS comment
            FROM pg_catalog.pg_namespace n WHERE n.nspname = ANY(%s::text[]) ORDER BY n.nspname
        """, (schemas,))
        inspected_schemas = list(cursor)
        cursor.execute(OBJECTS_SQL, (schemas,))
        objects = {}
        for row in cursor:
            objects[row["id"]] = {**row, "keys": [], "foreign_keys": []}

        cursor.execute(CONSTRAINTS_SQL, (schemas,))
        edges = []
        for row in cursor:
            object_id = row["object_id"]
            if object_id not in objects:
                continue
            if row["kind"] in ("p", "u"):
                objects[object_id]["keys"].append({
                    "name": row["constraint_name"],
                    "kind": "primary" if row["kind"] == "p" else "unique",
                    "columns": row["columns"],
                    "validated": row["validated"],
                })
                continue
            target = row["target_id"]
            edge = {
                "id": f"fk:{object_id}:{row['constraint_name']}",
                "source": "foreign_key",
                "from_object": object_id,
                "from_columns": row["columns"],
                "to_object": target,
                "to_columns": row["target_columns"],
                "cardinality": "many_to_one",
                "validated": row["validated"],
            }
            objects[object_id]["foreign_keys"].append(edge)
            if target in objects and edge["validated"]:
                edges.append(edge)

        cursor.execute(ACCESS_SQL, (roles, schemas))
        readable = {role: {} for role in roles}
        for row in cursor:
            readable[row["role_name"]][row["object_id"]] = row["readable_columns"]

    return {
        "database": db.info.dbname,
        "server_version": db.info.server_version,
        "schemas": inspected_schemas,
        "objects": objects,
        "relationships": edges,
        "readable_columns": readable,
    }
