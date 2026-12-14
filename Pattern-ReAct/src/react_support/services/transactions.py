"""Explicit SQLite initialization and atomic, idempotent simulated transactions."""

import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from typing import TYPE_CHECKING
from uuid import uuid4

from pydantic import ValidationError

from react_support.agent.state import Confirmation, PendingProposal, Replacement
from react_support.models.business_models import Inventory
from react_support.services.clock import BusinessClock
from react_support.services.errors import ServiceError
from react_support.services.repositories import StockRecord

if TYPE_CHECKING:
    from react_support.services.confirmations import ConfirmationService


_SCHEMA = (
    "CREATE TABLE sessions (session_id TEXT PRIMARY KEY, customer_id TEXT NOT NULL)",
    "CREATE TABLE stock (product_id TEXT PRIMARY KEY, "
    "quantity INTEGER NOT NULL CHECK(quantity>=0))",
    """CREATE TABLE proposals (
        proposal_id TEXT PRIMARY KEY, session_id TEXT NOT NULL REFERENCES sessions(session_id),
        payload TEXT NOT NULL, evidence TEXT NOT NULL,
        state TEXT NOT NULL CHECK(state IN ('pending','superseded','cancelled','completed')))
    """,
    "CREATE UNIQUE INDEX one_pending ON proposals(session_id) WHERE state='pending'",
    """CREATE TABLE confirmations (
        confirmation_id TEXT PRIMARY KEY,
        proposal_id TEXT NOT NULL UNIQUE REFERENCES proposals(proposal_id), payload TEXT NOT NULL)
    """,
    """CREATE TABLE replacements (
        replacement_id TEXT PRIMARY KEY,
        proposal_id TEXT NOT NULL UNIQUE REFERENCES proposals(proposal_id),
        confirmation_id TEXT NOT NULL UNIQUE REFERENCES confirmations(confirmation_id),
        operation_key TEXT NOT NULL UNIQUE, payload TEXT NOT NULL)
    """,
)


class StateStore:
    """Construction performs no I/O. Call initialize explicitly with initial fixture stock.

    Connections are short-lived and never shared across threads. BEGIN IMMEDIATE
    serializes stock checks, decrements, confirmations and replacement publication.
    """

    def __init__(self, path: Path, *, clock: BusinessClock) -> None:
        self.path = path.resolve()
        self.clock = clock

    def initialize(self, initial_stock: Sequence[StockRecord]) -> None:
        if len({row.product_id for row in initial_stock}) != len(initial_stock):
            raise ValueError("Initial stock contains duplicate products.")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection(create=True) as db:
            db.execute("BEGIN IMMEDIATE")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version == 0:
                # Refuse to adopt an unrelated database, rather than overwrite it.
                if db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchone():
                    raise ServiceError("state_schema", "The state database has an unknown schema.")
                for statement in _SCHEMA:
                    db.execute(statement)
                db.executemany(
                    "INSERT INTO stock VALUES (?, ?)",
                    [(row.product_id, row.available_quantity) for row in initial_stock],
                )
                db.execute("PRAGMA user_version=1")
            elif version != 1:
                raise ServiceError("state_schema", "The state database version is unsupported.")
            db.commit()

    @contextmanager
    def connection(self, *, create: bool = False) -> Iterator[sqlite3.Connection]:
        uri = self.path.as_uri() + ("?mode=rwc" if create else "?mode=rw")
        try:
            db = sqlite3.connect(uri, uri=True, timeout=5, isolation_level=None)
        except sqlite3.Error:
            raise ServiceError(
                "state_unavailable", "The simulated state database is unavailable.", retryable=True
            ) from None
        try:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            yield db
        except ValidationError:
            raise ServiceError(
                "state_corrupt", "Stored simulated state is invalid. Review the database."
            ) from None
        except sqlite3.Error:
            raise ServiceError(
                "state_unavailable",
                "The simulated state transaction failed. Please retry.",
                retryable=True,
            ) from None
        finally:
            if db.in_transaction:
                db.rollback()
            db.close()

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        with self.connection() as db:
            if db.execute("PRAGMA user_version").fetchone()[0] != 1:
                raise ServiceError("state_schema", "Initialize the simulated state database first.")
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()

    def get_inventory(self, product_id: str) -> Inventory | None:
        with self.connection() as db:
            row = db.execute(
                "SELECT quantity FROM stock WHERE product_id=?", (product_id,)
            ).fetchone()
        return (
            None
            if row is None
            else Inventory(
                product_id=product_id, available_quantity=row[0], checked_at=self.clock.now()
            )
        )


class ReplacementService:
    def __init__(self, confirmations: "ConfirmationService") -> None:
        self.confirmations = confirmations

    def create_replacement(self, order_id: str, item_id: str, confirmation_id: str) -> Replacement:
        trusted = self.confirmations
        with trusted.store.transaction() as db:
            row = db.execute(
                """SELECT p.*, c.payload AS confirmation FROM confirmations c
                JOIN proposals p ON p.proposal_id=c.proposal_id
                WHERE c.confirmation_id=? AND p.session_id=?""",
                (confirmation_id, trusted.session_id),
            ).fetchone()
            if row is None:
                raise ServiceError(
                    "confirmation_required", "An explicit current confirmation is required."
                )
            proposal = PendingProposal.model_validate_json(row["payload"])
            confirmation = Confirmation.model_validate_json(row["confirmation"])
            selection = trusted.orders.resolve_item(order_id, item_id)
            if (
                proposal.customer_id != trusted.context.customer_id
                or selection.order.customer_id != trusted.context.customer_id
                or confirmation.customer_id != trusted.context.customer_id
                or confirmation.confirmation_id != confirmation_id
                or confirmation.proposal_id != proposal.proposal_id
                or confirmation.confirmed_at < proposal.created_at
                or confirmation.expires_at > proposal.expires_at
                or (proposal.order_id, proposal.item_id) != (order_id, item_id)
                or proposal.product_id != selection.item.product_id
                or proposal.quantity != selection.item.quantity
            ):
                raise ServiceError(
                    "proposal_mismatch", "The confirmation does not match this operation."
                )
            # Return an already committed result even after expiry; never decrement twice.
            existing = db.execute(
                "SELECT payload FROM replacements WHERE confirmation_id=?", (confirmation_id,)
            ).fetchone()
            if existing is not None:
                return Replacement.model_validate_json(existing[0])
            now = trusted.clock.now()
            if confirmation.consumed_at is not None:
                raise ServiceError(
                    "confirmation_consumed", "This confirmation has already been consumed."
                )
            if row["state"] != "pending":
                raise ServiceError("proposal_inactive", "This proposal is no longer current.")
            if not confirmation.confirmed_at <= now < confirmation.expires_at:
                raise ServiceError(
                    "confirmation_expired", "This confirmation has expired. Request a new proposal."
                )
            trusted.validate_saved(proposal, row["evidence"])
            # Evidence checks may take time. Expiry also applies at the commit boundary.
            now = trusted.clock.now()
            if (
                not confirmation.confirmed_at
                <= now
                < min(confirmation.expires_at, proposal.expires_at)
            ):
                raise ServiceError(
                    "confirmation_expired", "This confirmation expired during verification."
                )
            operation_key = sha256(
                (f"replacement\0{proposal.customer_id}\0{order_id}\0{item_id}").encode()
            ).hexdigest()
            if db.execute(
                "SELECT 1 FROM replacements WHERE operation_key=?", (operation_key,)
            ).fetchone():
                raise ServiceError(
                    "already_replaced", "A simulated replacement already exists for this item."
                )
            updated = db.execute(
                "UPDATE stock SET quantity=quantity-? WHERE product_id=? AND quantity>=?",
                (proposal.quantity, proposal.product_id, proposal.quantity),
            )
            if updated.rowcount != 1:
                raise ServiceError(
                    "out_of_stock", "Stock changed. Request a new proposal when stock is available."
                )
            replacement = Replacement(
                replacement_id="SIM-REPL-" + uuid4().hex,
                proposal_id=proposal.proposal_id,
                confirmation_id=confirmation_id,
                idempotency_key=operation_key,
                customer_id=proposal.customer_id,
                order_id=order_id,
                item_id=item_id,
                product_id=proposal.product_id,
                quantity=proposal.quantity,
                created_at=now,
                delivery_estimate=proposal.delivery_estimate,
            )
            consumed = confirmation.model_copy(update={"consumed_at": now})
            db.execute(
                "INSERT INTO replacements VALUES (?, ?, ?, ?, ?)",
                (
                    replacement.replacement_id,
                    proposal.proposal_id,
                    confirmation_id,
                    operation_key,
                    replacement.model_dump_json(),
                ),
            )
            db.execute(
                "UPDATE confirmations SET payload=? WHERE confirmation_id=?",
                (
                    consumed.model_dump_json(),
                    confirmation_id,
                ),
            )
            db.execute(
                "UPDATE proposals SET state='completed' WHERE proposal_id=?",
                (proposal.proposal_id,),
            )
            return replacement
