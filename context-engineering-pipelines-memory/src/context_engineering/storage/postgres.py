"""Application schema and task/run records. Saver tables are owned by LangGraph."""

from contextlib import contextmanager
from hashlib import sha256
import json

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb


def task_key(identity):
    return (identity.owner_id, identity.project_id, identity.thread_id, identity.task_id)


def thread_key(identity):
    return json.dumps(task_key(identity)[:3], separators=(",", ":"))


def checkpoint_thread(identity):
    return sha256(thread_key(identity).encode()).hexdigest()


class PersistenceConflict(RuntimeError):
    pass


class Database:
    def __init__(self, connection):
        self.connection = connection

    def setup(self, migration_dir):
        with self.connection.transaction():
            self.connection.execute("SELECT pg_advisory_xact_lock(739824601)")
            self.connection.execute("CREATE SCHEMA IF NOT EXISTS context_memory")
            self.connection.execute("""CREATE TABLE IF NOT EXISTS context_memory.migrations
                (name text PRIMARY KEY, content_hash text NOT NULL)""")
            for path in sorted(migration_dir.glob("*.sql")):
                raw = path.read_bytes()
                digest = sha256(raw).hexdigest()
                old = self.connection.execute(
                    "SELECT content_hash FROM context_memory.migrations WHERE name=%s", (path.name,),
                ).fetchone()
                if old:
                    if old["content_hash"] != digest:
                        raise PersistenceConflict("applied application migration changed; create a new migration")
                    continue
                self.connection.execute(raw.decode("utf-8"), prepare=False)
                self.connection.execute("INSERT INTO context_memory.migrations VALUES (%s,%s)", (path.name, digest))
        if not (migration_dir / "001_persistence.sql").is_file():
            raise ValueError("application migration directory is missing 001_persistence.sql")

    @contextmanager
    def lock_thread(self, identity):
        key = thread_key(identity)
        locked = self.connection.execute(
            "SELECT pg_try_advisory_lock(hashtextextended(%s,0)) AS locked", (key,),
        ).fetchone()["locked"]
        if not locked:
            raise PersistenceConflict("another execution already owns this conversation")
        try:
            yield
        finally:
            self.connection.execute("SELECT pg_advisory_unlock(hashtextextended(%s,0))", (key,))

    def get_task(self, identity):
        return self.connection.execute(
            "SELECT * FROM context_memory.tasks WHERE (owner_id,project_id,thread_id,task_id)=(%s,%s,%s,%s)",
            task_key(identity),
        ).fetchone()

    def create_task(self, request, manifest):
        identity = request.identity
        with self.connection.transaction():
            self.connection.execute(
                "INSERT INTO context_memory.threads(owner_id,project_id,thread_id) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
                task_key(identity)[:3],
            )
            active = self.connection.execute(
                """SELECT task_id FROM context_memory.tasks WHERE (owner_id,project_id,thread_id)=(%s,%s,%s)
                AND status <> 'completed' LIMIT 1""", task_key(identity)[:3],
            ).fetchone()
            if active:
                raise PersistenceConflict("resume the unfinished task before starting another in this conversation")
            self.connection.execute(
                """INSERT INTO context_memory.tasks(owner_id,project_id,thread_id,task_id,request,manifest)
                VALUES (%s,%s,%s,%s,%s,%s)""",
                (*task_key(identity), Jsonb(request.model_dump(mode="json")), Jsonb(manifest)),
            )

    def task_status(self, identity, status):
        self.connection.execute(
            """UPDATE context_memory.tasks SET status=%s,updated_at=now()
            WHERE (owner_id,project_id,thread_id,task_id)=(%s,%s,%s,%s)""", (status, *task_key(identity)),
        )

    def begin_run(self, request):
        with self.connection.transaction():
            old = self.connection.execute(
                "SELECT run_id FROM context_memory.runs WHERE owner_id=%s AND project_id=%s AND run_id=%s",
                (request.identity.owner_id, request.identity.project_id, request.run_id),
            ).fetchone()
            if old:
                raise PersistenceConflict("run_id already used; create a fresh execution attempt ID")
            self.connection.execute(
                """UPDATE context_memory.runs SET status='interrupted',finished_at=now()
                WHERE (owner_id,project_id,thread_id,task_id)=(%s,%s,%s,%s) AND status='running'""",
                task_key(request.identity),
            )
            self.connection.execute(
                """UPDATE context_memory.call_traces SET status='interrupted'
                WHERE (owner_id,project_id,thread_id,task_id)=(%s,%s,%s,%s) AND status='running'""",
                task_key(request.identity),
            )
            self.connection.execute(
                """INSERT INTO context_memory.runs(owner_id,project_id,thread_id,task_id,run_id,status)
                VALUES (%s,%s,%s,%s,%s,'running')""",
                (*task_key(request.identity), request.run_id),
            )

    def end_run(self, request, status, calls, error_type=None):
        self.connection.execute(
            """UPDATE context_memory.runs SET status=%s,calls=%s,error_type=%s,finished_at=now()
            WHERE owner_id=%s AND project_id=%s AND run_id=%s""",
            (status, Jsonb([call.model_dump(mode="json") for call in calls]), error_type,
             request.identity.owner_id, request.identity.project_id, request.run_id),
        )


@contextmanager
def connect_database(settings):
    if settings.database_url is None:
        raise ValueError("DATABASE_URL is required for persistent execution; see scripts/setup/start_postgres.py")
    try:
        connection = psycopg.connect(
            settings.database_url.get_secret_value(), autocommit=True, row_factory=dict_row, connect_timeout=5,
        )
    except psycopg.OperationalError:
        raise RuntimeError("PostgreSQL connection failed; check DATABASE_URL and server availability") from None
    with connection:
        database = Database(connection)
        database.setup(settings.migration_dir)
        yield database
