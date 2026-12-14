"""Synthetic test data; tests never read the user's .env or call providers."""

import os
import socket
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from react_support.agent.state import PendingProposal
from react_support.config import Settings
from react_support.models.business_models import DeliveryEstimate, OrderItem
from react_support.rag.schemas import PolicyCitation


@pytest.fixture(autouse=True)
def isolated_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in tuple(os.environ):
        if name.lower() in Settings.model_fields:
            monkeypatch.delenv(name)

    def reject_network(*args: object, **kwargs: object) -> None:
        raise AssertionError("Offline tests must not make network connections.")

    monkeypatch.setattr(socket.socket, "connect", reject_network)
    monkeypatch.setattr(socket.socket, "connect_ex", reject_network)


@pytest.fixture
def settings_factory(tmp_path: Path) -> Callable[..., Settings]:
    def make_settings(**overrides: object) -> Settings:
        return Settings(project_root=tmp_path, _env_file=None, **overrides)

    return make_settings


@pytest.fixture
def instant() -> datetime:
    return datetime(2026, 12, 7, 10, tzinfo=UTC)


@pytest.fixture
def order_item() -> OrderItem:
    return OrderItem(
        item_id="ITEM-1",
        product_id="HEADPHONES-1",
        product_name="Demo headphones",
        category="electronics",
        quantity=1,
    )


@pytest.fixture
def delivery_estimate(instant: datetime) -> DeliveryEstimate:
    return DeliveryEstimate(
        product_id="HEADPHONES-1",
        region="CN",
        earliest_date=date(2026, 12, 9),
        latest_date=date(2026, 12, 11),
        generated_at=instant,
        assumptions=("Estimate only; stock must be rechecked.",),
    )


@pytest.fixture
def citation() -> PolicyCitation:
    return PolicyCitation(
        citation_id="defects-v1-section2",
        policy_id="defective-products",
        version="1",
        title="Synthetic defective product policy",
        section="Replacement options",
        source_path="data/policies/defects.md",
        text="Defective products may be replaced when the applicable policy permits it.",
        effective_from=date(2026, 1, 1),
    )


@pytest.fixture
def proposal(
    instant: datetime, delivery_estimate: DeliveryEstimate, citation: PolicyCitation
) -> PendingProposal:
    return PendingProposal(
        proposal_id="PROP-1",
        customer_id="CUST-1",
        order_id="ORD-1",
        item_id="ITEM-1",
        product_id="HEADPHONES-1",
        quantity=1,
        policy_citations=(citation,),
        delivery_estimate=delivery_estimate,
        created_at=instant,
        expires_at=instant + timedelta(minutes=15),
    )
