"""Explicit application assembly for Python scripts and IDEs; no import-time I/O."""

from collections.abc import Sequence
from dataclasses import replace
from threading import Lock

from react_support.agent.runner import ReActRunner
from react_support.config import Settings, load_settings
from react_support.llm.gateway import ChatGateway, create_gateway
from react_support.rag.retrieval import PolicyRetriever
from react_support.services.clock import BusinessClock, SystemClock
from react_support.services.confirmations import ConfirmationService
from react_support.services.errors import ServiceError
from react_support.services.orders import CustomerContext, OrderService
from react_support.services.repositories import (
    FixtureRepositories,
    StockRecord,
    load_fixture_repositories,
    load_fixture_stock,
)
from react_support.services.transactions import StateStore
from react_support.tools.registry import create_read_only_registry


class SupportApplication:
    def __init__(
        self,
        *,
        settings: Settings,
        clock: BusinessClock,
        gateway: ChatGateway,
        repositories: FixtureRepositories,
        retriever: PolicyRetriever,
        store: StateStore,
    ) -> None:
        self.settings, self.clock, self.gateway = settings, clock, gateway
        self.repositories, self.retriever, self.store = repositories, retriever, store
        self._sessions: dict[str, ReActRunner] = {}
        self._session_lock = Lock()

    def create_session(
        self,
        *,
        customer_id: str,
        session_id: str | None = None,
    ) -> ReActRunner:
        """Identity and optional resume ID come from trusted Python caller settings.

        Return the existing in-memory runner when the same persisted session is
        requested again. New application instances resume its durable proposal,
        confirmations and idempotency, but do not reconstruct conversation text.
        """
        context = CustomerContext(customer_id=customer_id)
        if session_id is not None and (not isinstance(session_id, str) or not session_id.strip()):
            raise ValueError("A resume session ID must be a nonempty string.")
        with self._session_lock:
            existing = self._sessions.get(session_id) if session_id is not None else None
            if existing is not None:
                if existing.state.customer_id != context.customer_id:
                    raise ServiceError("unauthorized", "This session belongs to another customer.")
                return existing
            confirmations = ConfirmationService(
                self.store,
                OrderService(self.repositories.orders, context=context),
                context=context,
                clock=self.clock,
                delivery=self.repositories.delivery,
                validate_evidence=self.retriever.validate_evidence,
                session_id=session_id,
                proposal_ttl_seconds=self.settings.proposal_ttl_seconds,
            )
            registry = create_read_only_registry(
                self.repositories,
                context=context,
                policy_retriever=self.retriever,
            )
            session = ReActRunner(
                self.gateway,
                registry,
                self.settings,
                clock=self.clock,
                confirmations=confirmations,
            )
            self._sessions[session.state.session_id] = session
            return session


def create_app(
    settings: Settings | None = None,
    *,
    clock: BusinessClock | None = None,
    gateway: ChatGateway | None = None,
    repositories: FixtureRepositories | None = None,
    retriever: PolicyRetriever | None = None,
    store: StateStore | None = None,
    initial_stock: Sequence[StockRecord] | None = None,
) -> SupportApplication:
    """Validate selected services and local policy files, then initialize state.

    Policy retrieval is local keyword search over the source Markdown files; it
    needs no embedding credentials, index build, or vector database.
    Supplying custom repositories also requires a matching stock seed or an
    explicitly supplied store. Ordinary use loads the project's synthetic fixtures.
    """
    settings = settings if settings is not None else load_settings()
    clock = clock if clock is not None else BusinessClock(SystemClock(), settings.timezone)
    if gateway is None:
        settings.validate_for_chat()
    if retriever is None:
        retriever = PolicyRetriever(settings, clock=clock)
        retriever.validate_sources()
    if repositories is not None and initial_stock is None and store is None:
        raise ValueError("Supply matching initial_stock or a state store with custom repositories.")
    repositories = (
        repositories if repositories is not None else load_fixture_repositories(clock=clock)
    )
    gateway = gateway if gateway is not None else create_gateway(settings)
    ledger = store if store is not None else StateStore(settings.state_db_path, clock=clock)
    if initial_stock is not None:
        seed = initial_stock
    elif store is not None:
        seed = ()  # An injected store is explicitly initialized and owned by the caller.
    else:
        seed = load_fixture_stock()
    if store is None or initial_stock is not None:
        ledger.initialize(seed)
    return SupportApplication(
        settings=settings,
        clock=clock,
        gateway=gateway,
        retriever=retriever,
        repositories=replace(repositories, inventory=ledger),
        store=ledger,
    )
