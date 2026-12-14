import re
from collections.abc import Iterator
from contextlib import contextmanager

import psycopg
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg import sql
from psycopg.rows import dict_row
from sqlalchemy import Engine


@contextmanager
def postgres_saver(engine: Engine, *, setup: bool = False) -> Iterator[PostgresSaver]:
    if engine.dialect.name != "postgresql":
        raise ValueError("Production agent checkpoints require PostgreSQL")
    schema_map = engine.get_execution_options().get("schema_translate_map") or {}
    schema = schema_map.get(None) or "agent_checkpoints"
    if not re.fullmatch(r"[a-zA-Z0-9_]+", schema):
        raise ValueError("Invalid checkpoint schema")
    connection_string = engine.url.set(drivername="postgresql").render_as_string(
        hide_password=False
    )
    with psycopg.connect(
        connection_string,
        autocommit=True,
        prepare_threshold=0,
        row_factory=dict_row,
        connect_timeout=5,
    ) as connection:
        if setup:
            connection.execute(
                sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(sql.Identifier(schema))
            )
        connection.execute(sql.SQL("SET search_path TO {}").format(sql.Identifier(schema)))
        saver = PostgresSaver(connection)
        if setup:
            saver.setup()
        yield saver


def setup_checkpoint_storage(engine: Engine) -> None:
    with postgres_saver(engine, setup=True):
        pass
