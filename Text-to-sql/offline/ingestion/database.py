"""Provision and verify the dedicated local PostgreSQL development database."""

from dataclasses import dataclass, field
import os
from pathlib import Path
import secrets
import subprocess
from urllib.parse import quote

from dotenv import dotenv_values, set_key
import psycopg
from psycopg import errors, sql
from psycopg.conninfo import conninfo_to_dict

from .olist import DB_NAME, TABLES


ADMIN_ROLE = "olist_admin"
LOADER_ROLE = "olist_loader"
CATALOG_ROLE = "olist_catalog"
SALES_ROLE = "olist_sales"
DELIVERY_ROLE = "olist_delivery"
SALES_VIEWS = ("sales_items", "sales_customer_repeat_yearly")
DELIVERY_VIEWS = ("delivery_orders", "seller_delivery_orders")


@dataclass(frozen=True)
class LocalDatabase:
    port: int
    admin_password: str = field(repr=False)
    dsns: dict[str, str] = field(repr=False)

    def connect(self, role: str):
        return psycopg.connect(self.dsns[role], connect_timeout=10)


def _dsn(role: str, password: str, port: int) -> str:
    return f"postgresql://{role}:{quote(password, safe='')}@127.0.0.1:{port}/{DB_NAME}"


def _configured_value(name: str, values: dict) -> str:
    file_value = values.get(name) or ""
    env_value = os.getenv(name, "")
    if file_value and env_value and file_value != env_value:
        raise ValueError(f"Conflicting local settings for {name}. Resolve the environment and .env values.")
    return env_value or file_value


def _local_password(dsn: str, role: str, port: int) -> str:
    options = conninfo_to_dict(dsn)
    expected = {"host": "127.0.0.1", "port": str(port), "dbname": DB_NAME, "user": role}
    if any(options.get(key) != value for key, value in expected.items()) or not options.get("password"):
        raise ValueError(f"Use the dedicated local database DSN for {role} on port {port}.")
    if set(options) - {*expected, "password"}:
        raise ValueError(f"Unexpected connection options in the local DSN for {role}.")
    return options["password"]


def prepare_local_credentials(offline_root: Path, online_root: Path, default_port: int = 15432) -> LocalDatabase:
    """Create missing local credentials while preserving existing project settings."""
    offline_env = offline_root / ".env"
    online_env = online_root / ".env"
    offline_values = dotenv_values(offline_env) if offline_env.is_file() else {}
    online_values = dotenv_values(online_env) if online_env.is_file() else {}

    port = int(_configured_value("OFFLINE_POSTGRES_PORT", offline_values) or default_port)
    if not 1 <= port <= 65535:
        raise ValueError("OFFLINE_POSTGRES_PORT must be a valid TCP port.")
    admin_password = _configured_value("OFFLINE_ADMIN_PASSWORD", offline_values) or secrets.token_urlsafe(32)
    dsns = {ADMIN_ROLE: _dsn(ADMIN_ROLE, admin_password, port)}
    passwords = [admin_password]
    pending = [(offline_env, offline_values, "OFFLINE_POSTGRES_PORT", str(port)),
               (offline_env, offline_values, "OFFLINE_ADMIN_PASSWORD", admin_password)]

    for role, env_path, values, variable in (
        (LOADER_ROLE, offline_env, offline_values, "OFFLINE_INGEST_DSN"),
        (CATALOG_ROLE, offline_env, offline_values, "OFFLINE_CATALOG_DSN"),
        (SALES_ROLE, online_env, online_values, "ONLINE_SALES_DSN"),
        (DELIVERY_ROLE, online_env, online_values, "ONLINE_DELIVERY_DSN"),
    ):
        dsn = _configured_value(variable, values) or _dsn(role, secrets.token_urlsafe(32), port)
        passwords.append(_local_password(dsn, role, port))
        dsns[role] = dsn
        pending.append((env_path, values, variable, dsn))

    if len(set(passwords)) != len(passwords):
        raise ValueError("Use a distinct password for every local PostgreSQL login.")

    for env_path, values, variable, value in pending:
        if not values.get(variable):
            env_path.touch(exist_ok=True)
            set_key(str(env_path), variable, value)

    return LocalDatabase(port, admin_password, dsns)


def start_postgres(config: LocalDatabase, offline_root: Path) -> None:
    environment = os.environ.copy()
    environment.update(
        OFFLINE_POSTGRES_PORT=str(config.port), OFFLINE_ADMIN_PASSWORD=config.admin_password,
    )
    subprocess.run(
        ["docker", "compose", "up", "-d", "--wait"],
        cwd=offline_root, env=environment, check=True,
    )


def bootstrap(config: LocalDatabase, migration: Path) -> int:
    with config.connect(ADMIN_ROLE) as db:
        version = db.info.server_version
        if db.info.dbname != DB_NAME or db.info.user != ADMIN_ROLE:
            raise ValueError("Bootstrap requires the dedicated local commerce_analytics database.")
        if not 170000 <= version < 180000:
            raise ValueError(f"Stage 1 expects PostgreSQL 17. Server reported {version}.")

        db.execute(migration.read_text(encoding="utf-8"))
        for role in (LOADER_ROLE, CATALOG_ROLE, SALES_ROLE, DELIVERY_ROLE):
            identifier = sql.Identifier(role)
            if not db.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role,)).fetchone():
                db.execute(sql.SQL("CREATE ROLE {}").format(identifier))
            password = _local_password(config.dsns[role], role, config.port)
            db.execute(sql.SQL(
                "ALTER ROLE {} WITH LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE "
                "NOREPLICATION NOBYPASSRLS NOINHERIT PASSWORD {}"
            ).format(identifier, sql.Literal(password)))
            if db.execute(
                "SELECT 1 FROM pg_auth_members m JOIN pg_roles r ON r.oid = m.member WHERE r.rolname = %s",
                (role,),
            ).fetchone():
                raise ValueError(f"Unexpected role membership for {role}.")

        db.execute("""
            REVOKE ALL ON DATABASE commerce_analytics FROM PUBLIC, olist_loader, olist_catalog, olist_sales, olist_delivery;
            REVOKE ALL ON SCHEMA public, commerce, analytics FROM PUBLIC, olist_loader, olist_catalog, olist_sales, olist_delivery;
            REVOKE ALL ON ALL TABLES IN SCHEMA commerce, analytics FROM PUBLIC, olist_loader, olist_catalog, olist_sales, olist_delivery;
            GRANT CONNECT ON DATABASE commerce_analytics TO olist_loader, olist_catalog, olist_sales, olist_delivery;
            GRANT TEMPORARY ON DATABASE commerce_analytics TO olist_loader;
            GRANT USAGE ON SCHEMA commerce TO olist_loader;
            GRANT USAGE ON SCHEMA analytics TO olist_catalog, olist_sales, olist_delivery;
            GRANT SELECT ON analytics.sales_items, analytics.sales_customer_repeat_yearly TO olist_sales;
            GRANT SELECT ON analytics.delivery_orders, analytics.seller_delivery_orders TO olist_delivery;
        """)
        db.execute(sql.SQL("GRANT SELECT, INSERT, TRUNCATE ON {} TO olist_loader").format(
            sql.SQL(", ").join(sql.Identifier("commerce", table) for table in TABLES)
        ))
        db.execute("ALTER ROLE olist_loader IN DATABASE commerce_analytics SET default_transaction_read_only = off")
        for role in (CATALOG_ROLE, SALES_ROLE, DELIVERY_ROLE):
            db.execute(sql.SQL("ALTER ROLE {} IN DATABASE commerce_analytics SET default_transaction_read_only = on")
                       .format(sql.Identifier(role)))
            db.execute(sql.SQL("ALTER ROLE {} IN DATABASE commerce_analytics SET search_path TO pg_catalog, analytics")
                       .format(sql.Identifier(role)))

    print(f"Bootstrapped {DB_NAME} on PostgreSQL {version // 10000}.{version % 10000}.")
    return version


def _check_denied(config: LocalDatabase, role: str, statements: list[str]) -> None:
    for statement in statements:
        with config.connect(role) as db:
            db.execute("SET TRANSACTION READ WRITE")
            try:
                db.execute(statement)
            except errors.InsufficientPrivilege:
                continue
            db.rollback()
            raise RuntimeError(f"Unexpected privilege for {role}: {statement}")


def verify(config: LocalDatabase) -> None:
    common_denials = [
        "SELECT 1 FROM commerce.customers LIMIT 1",
        "SELECT 1 FROM commerce.order_payments LIMIT 1",
        "SELECT 1 FROM commerce.order_reviews LIMIT 1",
        "UPDATE commerce.orders SET order_status = 'delivered' WHERE false",
        "CREATE TABLE analytics.stage1_permission_check (id int)",
        "CREATE TEMP TABLE stage1_permission_check (id int)",
    ]
    for role, allowed, other in (
        (SALES_ROLE, SALES_VIEWS, DELIVERY_VIEWS),
        (DELIVERY_ROLE, DELIVERY_VIEWS, SALES_VIEWS),
        (CATALOG_ROLE, (), SALES_VIEWS + DELIVERY_VIEWS),
    ):
        with config.connect(role) as db:
            if db.info.user != role or db.execute("SHOW transaction_read_only").fetchone()[0] != "on":
                raise RuntimeError(f"{role} lacks the expected read-only login configuration.")
            for view in allowed:
                if db.execute(sql.SQL("SELECT 1 FROM {} LIMIT 1").format(sql.Identifier("analytics", view))).fetchone() is None:
                    raise RuntimeError(f"{role} could read {view} but the view is empty.")
                if db.execute("SELECT has_table_privilege(%s, 'INSERT, UPDATE, DELETE, TRUNCATE')",
                              (f"analytics.{view}",)).fetchone()[0]:
                    raise RuntimeError(f"{role} has a write grant on {view}.")
            if role == CATALOG_ROLE:
                views = {row[0] for row in db.execute("""
                    SELECT c.relname FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace
                    WHERE n.nspname = 'analytics' AND c.relkind = 'v'
                """)}
                if not set(SALES_VIEWS + DELIVERY_VIEWS) <= views:
                    raise RuntimeError("Catalog role could not inspect every reporting view.")
        denials = common_denials + [f"SELECT 1 FROM analytics.{view} LIMIT 1" for view in other]
        _check_denied(config, role, denials)
        print(f"Verified {role}: {len(allowed)} populated views and {len(denials)} denied operations.")

    with config.connect(LOADER_ROLE) as db:
        for table in TABLES:
            relation = f"commerce.{table}"
            if not all(db.execute("SELECT has_table_privilege(%s, %s)", (relation, privilege)).fetchone()[0]
                       for privilege in ("SELECT", "INSERT", "TRUNCATE")):
                raise RuntimeError(f"Loader is missing a required privilege on {relation}.")
            if db.execute("SELECT has_table_privilege(%s, 'UPDATE, DELETE')", (relation,)).fetchone()[0]:
                raise RuntimeError(f"Loader has unnecessary privileges on {relation}.")
        db.execute("CREATE TEMP TABLE stage1_loader_check (id int) ON COMMIT DROP")
    loader_denials = [
        "DELETE FROM commerce.orders WHERE false",
        "CREATE TABLE commerce.stage1_permission_check (id int)",
        "SELECT 1 FROM analytics.sales_items LIMIT 1",
    ]
    _check_denied(config, LOADER_ROLE, loader_denials)
    print(f"Verified {LOADER_ROLE}: {len(TABLES)} approved source tables and {len(loader_denials)} denied operations.")
