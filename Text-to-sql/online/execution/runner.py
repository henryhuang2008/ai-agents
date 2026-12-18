"""Execute only validated queries through a short-lived restricted PostgreSQL session."""

import json
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, time
from decimal import Decimal
from math import ceil
from threading import Event, Thread
from time import monotonic
from uuid import uuid4

import psycopg

from grounding.artifacts import CatalogArtifactError, read_published_catalog
from grounding.live_access import PROFILE_ROLES, filter_current_objects, inspect_current
from settings import OnlineSettings
from validation.policy import bind_value, compile_query, QueryDenied
LOCK_NAMESPACE = 70119
ROLE_SLOTS = {"olist_sales": 1, "olist_delivery": 2}
GLOBAL_SLOTS = range(10, 14)
FETCH_SIZE = 32


@dataclass(frozen=True)
class QueryLimits:
    statement_ms: int = 3000
    lock_ms: int = 500
    max_rows: int = 200
    max_bytes: int = 1024 * 1024

    def __post_init__(self):
        for (value, minimum, maximum) in (
            (self.statement_ms, 1, 3000), (self.lock_ms, 1, 500),
            (self.max_rows, 1, 200), (self.max_bytes, 128, 1024 * 1024),
        ):
            if type(value) is not int or not minimum <= value <= maximum:
                raise ValueError("Query limits may only be lowered from the local pilot defaults.")


class ExecutionError(RuntimeError):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def connect_analyst(settings: OnlineSettings, limits: QueryLimits, connect_timeout=5):
    if not settings.query_dsn:
        raise ExecutionError("infrastructure_failure", "The restricted analyst login is not configured.")
    return psycopg.connect(
        settings.query_dsn, connect_timeout=connect_timeout,
        options="-c search_path=pg_catalog -c default_transaction_read_only=on "
                f"-c statement_timeout={limits.statement_ms} -c lock_timeout={limits.lock_ms} "
                "-c idle_in_transaction_session_timeout=10000",
        autocommit=True,
    )


def check_session(db, role, schemas, database):
    allowed = db.execute("""
        SELECT current_user = %s AND session_user = %s
               AND current_setting('transaction_read_only') = 'on'
               AND current_setting('search_path') = 'pg_catalog'
               AND current_database() = %s
               AND NOT (r.rolsuper OR r.rolbypassrls OR r.rolcreatedb OR r.rolcreaterole OR r.rolreplication)
               AND NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_database AS d
                   WHERE d.datname = current_database() AND d.datdba = r.oid
               )
               AND NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_namespace AS n
                   WHERE n.nspname = ANY(%s::text[]) AND n.nspowner = r.oid
               )
               AND NOT EXISTS (
                   SELECT 1 FROM pg_catalog.pg_class AS c
                   JOIN pg_catalog.pg_namespace AS n ON n.oid = c.relnamespace
                   WHERE n.nspname = ANY(%s::text[]) AND c.relowner = r.oid
               )
        FROM pg_catalog.pg_roles AS r WHERE r.rolname = current_user
    """, (role, role, database, schemas, schemas)).fetchone()
    if allowed != (True,):
        raise ExecutionError("denied", "PostgreSQL did not establish the required restricted analyst session.")


def acquire_slot(db, role):
    def acquire(slot):
        return db.execute("SELECT pg_catalog.pg_try_advisory_xact_lock(%s, %s)",
                          (LOCK_NAMESPACE, slot)).fetchone()[0]

    if not acquire(ROLE_SLOTS[role]) or not any(acquire(slot) for slot in GLOBAL_SLOTS):
        raise ExecutionError("busy", "The database query concurrency limit is reached. Try again shortly.")


def check_cancelled(cancel_event):
    if cancel_event is not None and cancel_event.is_set():
        raise ExecutionError("cancelled", "The query was cancelled.")


@contextmanager
def cancel_active_query(db, cancel_event):
    if cancel_event is None:
        yield
        return
    done = Event()

    def watch():
        while not done.wait(0.02):
            if not cancel_event.is_set():
                continue
            try:
                db.cancel_safe(timeout=1.0)
            except psycopg.Error:
                # The active statement may have already finished. Boundary checks still stop fetching.
                pass
            return

    worker = Thread(target=watch, daemon=True)
    worker.start()
    try:
        yield
    finally:
        done.set()
        worker.join()


def set_remaining_timeout(db, deadline, cancel_event):
    check_cancelled(cancel_event)
    remaining_ms = ceil((deadline - monotonic()) * 1000)
    if remaining_ms <= 0:
        raise ExecutionError("timeout", "The query exceeded the statement time budget.")
    db.execute("SELECT pg_catalog.set_config('statement_timeout', %s, true)", (str(remaining_ms),))
    check_cancelled(cancel_event)


def json_value(value):
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (date, time)):
        return value.isoformat()
    raise TypeError("The database returned a value outside the supported result types.")


def compact_json(value):
    return json.dumps(value, ensure_ascii=True, allow_nan=False, separators=(",", ":"), default=json_value)


def fetch_bounded(db, query, params, limits, cancel_event):
    deadline = monotonic() + limits.statement_ms / 1000
    rows = []
    reason = None
    with psycopg.RawServerCursor(db, f"olist_query_{uuid4().hex}", scrollable=False) as cursor:
        set_remaining_timeout(db, deadline, cancel_event)
        cursor.execute(query, params)
        columns = [field.name for field in cursor.description]
        size = len(compact_json({"columns": columns, "rows": []}))
        if size > limits.max_bytes:
            raise ExecutionError("result_limit", "Column metadata exceeds the configured result budget.")
        while reason is None:
            set_remaining_timeout(db, deadline, cancel_event)
            batch = cursor.fetchmany(min(FETCH_SIZE, limits.max_rows - len(rows) + 1))
            check_cancelled(cancel_event)
            if not batch:
                break
            for row in batch:
                if len(rows) >= limits.max_rows:
                    reason = "row_limit"
                    break
                try:
                    serialized = compact_json(row)
                except (TypeError, ValueError):
                    raise ExecutionError("execution_failure", "The query returned an unsupported result value.") from None
                item_bytes = len(serialized) + int(bool(rows))
                if size + item_bytes > limits.max_bytes:
                    reason = "byte_limit"
                    break
                rows.append(json.loads(serialized))
                size += item_bytes
        check_cancelled(cancel_event)
        if monotonic() >= deadline:
            raise ExecutionError("timeout", "The query exceeded the statement time budget.")
    return {
        "columns": columns, "rows": rows, "data_bytes": size,
        "truncated": reason is not None, "truncation_reason": reason,
    }


def execute_proposal(proposal, settings: OnlineSettings, catalog_dir, grounded, *,
                     limits=QueryLimits(), cancel_event=None, max_age_seconds=86400, connect_timeout=5, question=None):
    """Validate against current authorization and execute under the trusted analyst profile."""
    check_cancelled(cancel_event)
    profile = settings.profile
    role = PROFILE_ROLES.get(profile)
    if role not in ROLE_SLOTS or grounded.get("profile") != profile:
        raise ExecutionError("denied", "The request has no approved analyst execution profile.")
    try:
        published = read_published_catalog(catalog_dir, max_age_seconds=max_age_seconds)
    except CatalogArtifactError:
        raise ExecutionError("catalog_stale", "Refresh the published catalog before executing this proposal.") from None
    if published.version != grounded.get("catalog_version"):
        raise ExecutionError("catalog_stale", "The active catalog changed. Ground the question again.")
    approved = published.catalog["profiles"].get(profile)
    if not approved or approved["database_role"] != role:
        raise ExecutionError("denied", "The request has no approved analyst execution profile.")
    initial = grounded.get("objects", {})
    if any(approved["objects"].get(name) != obj for name, obj in initial.items()):
        raise QueryDenied("The grounded objects exceed the published profile.")
    if any(edge not in approved["relationships"] for edge in grounded.get("relationships", [])):
        raise QueryDenied("The grounded relationships exceed the published profile.")
    schemas = sorted({obj["schema_name"] for obj in approved["objects"].values()} | {"commerce", "analytics"})
    try:
        with connect_analyst(settings, limits, connect_timeout) as db:
            with db.transaction(), cancel_active_query(db, cancel_event):
                db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
                check_session(db, role, schemas, published.manifest["source_database"])
                acquire_slot(db, role)
                observed, readable = inspect_current(db, sorted(initial))
                context = filter_current_objects({**approved, "objects": initial,
                                                  "relationships": grounded.get("relationships", [])}, observed, readable)
                check_cancelled(cancel_event)
                query = compile_query(proposal, context, question=question)
                params = tuple(bind_value(parameter) for parameter in proposal.parameters)
                result = fetch_bounded(db, query, params, limits, cancel_event)
        return {"status": "success", "profile": profile, "catalog_version": published.version, **result}
    except psycopg.errors.QueryCanceled:
        check_cancelled(cancel_event)
        raise ExecutionError("timeout", "PostgreSQL cancelled the query at the statement timeout.") from None
    except psycopg.errors.LockNotAvailable:
        raise ExecutionError("timeout", "PostgreSQL stopped waiting for a database lock.") from None
    except psycopg.errors.InsufficientPrivilege:
        raise ExecutionError("denied", "PostgreSQL denied access under the analyst login.") from None
    except (psycopg.errors.UndefinedColumn, psycopg.errors.UndefinedTable, psycopg.errors.UndefinedFunction):
        raise ExecutionError("reference_error", "A relation, column, or function is unavailable in PostgreSQL.") from None
    except psycopg.OperationalError:
        raise ExecutionError("infrastructure_failure", "The restricted PostgreSQL session is unavailable.") from None
    except psycopg.Error:
        raise ExecutionError("execution_failure", "PostgreSQL could not complete the approved query.") from None
