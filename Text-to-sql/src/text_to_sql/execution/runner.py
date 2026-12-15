"""Execute only validated queries through a short-lived restricted PostgreSQL session."""

import json
import os
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, time
from decimal import Decimal
from math import ceil
from threading import Event, Thread
from time import monotonic
from uuid import uuid4

import psycopg

from text_to_sql.catalog.postgres import inspect_database
from text_to_sql.catalog.snapshot import authorized_context, catalog_content, read_settings, read_snapshot

from .policy import bind_value, compile_query

ROLE_PASSWORDS = {
    "olist_sales": "OLIST_SALES_PASSWORD",
    "olist_delivery": "OLIST_DELIVERY_PASSWORD",
}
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


def connect_analyst(role, limits):
    password = os.environ.get(ROLE_PASSWORDS[role])
    if not password:
        raise ExecutionError("infrastructure_failure", "The restricted analyst login is not configured.")
    return psycopg.connect(
        host="127.0.0.1", port=os.environ.get("OLIST_POSTGRES_PORT", "15432"),
        dbname="commerce_analytics", user=role, password=password, connect_timeout=5,
        options="-c search_path=pg_catalog,pg_temp -c default_transaction_read_only=on "
                f"-c statement_timeout={limits.statement_ms} -c lock_timeout={limits.lock_ms} "
                "-c idle_in_transaction_session_timeout=10000",
        autocommit=True,
    )


def check_session(db, role, schemas):
    allowed = db.execute("""
        SELECT current_user = %s AND session_user = %s
               AND current_setting('transaction_read_only') = 'on'
               AND current_setting('search_path') = 'pg_catalog,pg_temp'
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
    """, (role, role, schemas, schemas)).fetchone()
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


def execute_proposal(proposal, profile, *, root, limits=QueryLimits(), cancel_event=None):
    """Validate against current authorization and execute under the trusted analyst profile."""
    check_cancelled(cancel_event)
    policy, business = read_settings(
        root / "configs" / "catalog-policy.yaml",
        root / "configs" / "business" / "olist.yaml",
    )
    role = policy["profiles"].get(profile, {}).get("database_role")
    if role not in ROLE_PASSWORDS:
        raise ExecutionError("denied", "The request has no approved analyst execution profile.")
    snapshot = read_snapshot(root / "data" / "catalog")
    try:
        with connect_analyst(role, limits) as db:
            with db.transaction(), cancel_active_query(db, cancel_event):
                db.execute("SET TRANSACTION READ ONLY")
                check_session(db, role, policy["schemas"])
                acquire_slot(db, role)
                live = catalog_content(inspect_database(db, policy), policy, business)
                try:
                    context = authorized_context(snapshot, live, profile)
                except ValueError:
                    raise ExecutionError("catalog_stale", "Refresh the catalog before executing this proposal.") from None
                check_cancelled(cancel_event)
                query = compile_query(proposal, context)
                params = tuple(bind_value(parameter) for parameter in proposal.parameters)
                result = fetch_bounded(db, query, params, limits, cancel_event)
        return {"status": "success", "profile": profile, "catalog_version": context["catalog_version"], **result}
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
