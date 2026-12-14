"""Exercise all upgrade/downgrade steps in one disposable PostgreSQL schema."""

import subprocess
import sys
import uuid

from sqlalchemy.schema import CreateSchema, DropSchema

from db.session import engine


def main() -> None:
    if engine.dialect.name != "postgresql":
        raise SystemExit("Migration verification requires PostgreSQL")
    schema = f"verify_{uuid.uuid4().hex}"
    with engine.begin() as connection:
        connection.execute(CreateSchema(schema))
    command = [sys.executable, "-m", "alembic", "-x", f"schema={schema}"]
    try:
        for operation in (
            ["upgrade", "head"],
            ["check"],
            ["downgrade", "base"],
            ["upgrade", "head"],
            ["check"],
        ):
            subprocess.run(command + operation, check=True)
        print("PASS: migration upgrade/check/downgrade/re-upgrade in an isolated schema")
    finally:
        assert schema.startswith("verify_") and len(schema) == 39
        with engine.begin() as connection:
            connection.execute(DropSchema(schema, cascade=True))


if __name__ == "__main__":
    main()
