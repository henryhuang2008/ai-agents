from collections.abc import Callable
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from shutil import copytree
from zoneinfo import ZoneInfo

import pytest

from react_support.agent import prompts
from react_support.agent.runner import ReActRunner
from react_support.config import PROJECT_ROOT, Settings
from react_support.llm.schemas import ChatResult
from react_support.rag.documents import load_policy_corpus, split_policy_corpus
from react_support.rag.retrieval import PolicyRetriever
from react_support.rag.schemas import ChunkingConfig
from react_support.services.clock import BusinessClock, FixedClock
from react_support.services.confirmations import ConfirmationService
from react_support.services.orders import CustomerContext, OrderService
from react_support.services.repositories import load_fixture_repositories, load_fixture_stock
from react_support.services.transactions import StateStore
from react_support.tools.registry import create_read_only_registry
from tests.support.fakes import FakeGateway


@pytest.fixture
def workflow(settings_factory: Callable[..., Settings], tmp_path: Path, instant: datetime):
    copytree(PROJECT_ROOT / "data/policies", tmp_path / "policies")
    settings = settings_factory(
        policy_source_dir=tmp_path / "policies",
        trace_enabled=True,
    )
    clock = BusinessClock(FixedClock(instant), ZoneInfo("Asia/Shanghai"))
    repositories = load_fixture_repositories(clock=clock)
    return settings, clock, repositories


def model(text: str) -> ChatResult:
    return ChatResult(text=text, provider="deepseek", model="offline-model")


@pytest.mark.parametrize("enable_transactions", [False, True])
def test_full_react_trajectory_uses_real_local_retrieval_and_returns_offer(
    workflow, enable_transactions
) -> None:
    settings, clock, repositories = workflow
    chunks = split_policy_corpus(
        load_policy_corpus(settings.policy_source_dir),
        ChunkingConfig(chunk_size=settings.policy_chunk_size, chunk_overlap=settings.policy_chunk_overlap),
    )
    citation = next(
        chunk
        for chunk in chunks
        if chunk.section_key == "defective-audio@2#defective-audio-window"
    )
    answer = (
        f"The defect policy supports this replacement request [{citation.chunk_id}]."
        " Estimated arrival is 9–11 December 2026; arrival is not guaranteed."
        "\n\n" + prompts.OFFER
    )
    gateway = FakeGateway(
        [
            model('Action: get_order\nAction Input: {"order_id":"ORD-1001"}'),
            model(
                'Action: get_return_policy\nAction Input: {"order_id":"ORD-1001",'
                '"item_id":"ITEM-1001-1","question":"Defective audio replacement window?"}'
            ),
            model('Action: check_inventory\nAction Input: {"product_id":"HP-001"}'),
            model('Action: estimate_delivery\nAction Input: {"product_id":"HP-001","region":"CN"}'),
            model("Final Answer: " + answer),
        ]
    )
    context = CustomerContext(customer_id="CUST-001")
    retriever = PolicyRetriever(settings, clock=clock)
    confirmations = None
    if enable_transactions:
        store = StateStore(settings.state_db_path, clock=clock)
        store.initialize(load_fixture_stock())
        repositories = replace(repositories, inventory=store)
        confirmations = ConfirmationService(
            store,
            OrderService(repositories.orders, context=context),
            context=context,
            clock=clock,
            delivery=repositories.delivery,
            validate_evidence=retriever.validate_evidence,
        )
    registry = create_read_only_registry(
        repositories,
        context=context,
        policy_retriever=retriever,
    )
    runner = ReActRunner(gateway, registry, settings, clock=clock, confirmations=confirmations)
    response = runner.handle_message("My headphones arrived yesterday with one side not working.")
    assert response.status == "answered"
    assert response.tool_steps == 4 and len(response.tool_trace) == 4
    assert response.citations[0].text == citation.text
    assert response.citations[0].source_path == citation.source_path
    assert response.tool_trace[1].observation.data["citations"][0]["text"].endswith("\n")
    assert response.replacement is None
    if enable_transactions:
        assert response.pending_proposal is not None
        proposal = response.pending_proposal
        assert f"confirm {proposal.proposal_id}" in response.answer
        created = runner.handle_message(f"confirm {proposal.proposal_id}")
        assert created.status == "answered" and created.replacement.simulated
        assert repositories.inventory.get_inventory("HP-001").available_quantity == 11
        assert (
            runner.handle_message(f"confirm {proposal.proposal_id}").replacement
            == created.replacement
        )
        return
    assert response.answer == answer and response.pending_proposal is None
    assert not settings.state_db_path.exists()
    assert repositories.inventory.get_inventory("HP-001").available_quantity == 12


def test_incomplete_real_retrieval_cannot_be_used_for_positive_answer(workflow) -> None:
    settings, clock, repositories = workflow
    settings = Settings(_env_file=None, **{**settings.model_dump(), "policy_max_excerpts": 1})
    identifier = next(
        chunk.chunk_id
        for chunk in split_policy_corpus(
            load_policy_corpus(settings.policy_source_dir),
            ChunkingConfig(chunk_size=settings.policy_chunk_size, chunk_overlap=settings.policy_chunk_overlap),
        )
        if chunk.section_key == "defective-audio@2#defective-audio-window"
    )
    gateway = FakeGateway(
        [
            model('Action: get_order\nAction Input: {"order_id":"ORD-1001"}'),
            model(
                'Action: get_return_policy\nAction Input: {"order_id":"ORD-1001",'
                '"item_id":"ITEM-1001-1","question":"Defective audio replacement window?"}'
            ),
            model(f"Final Answer: The policy supports a replacement [{identifier}]."),
            model("Final Answer: " + prompts.UNVERIFIED),
        ]
    )
    registry = create_read_only_registry(
        repositories,
        context=CustomerContext(customer_id="CUST-001"),
        policy_retriever=PolicyRetriever(settings, clock=clock),
    )
    response = ReActRunner(gateway, registry, settings, clock=clock).handle_message(
        "Can I replace it?"
    )
    assert response.status == "insufficient_evidence" and response.repairs == 1
    assert response.answer == prompts.UNVERIFIED and not response.citations


@pytest.mark.parametrize("change", ["none", "citation", "scope", "omitted", "source"])
def test_saved_evidence_revalidation_checks_current_sources(workflow, change):
    settings, clock, repositories = workflow
    selection = OrderService(
        repositories.orders, context=CustomerContext(customer_id="CUST-001")
    ).resolve_item("ORD-1001", "ITEM-1001-1")
    retriever = PolicyRetriever(settings, clock=clock)
    evidence = retriever.retrieve(selection, "Defective audio replacement window?")
    assert evidence.status == "found" and len(evidence.citations) > 1
    if change == "citation":
        evidence = evidence.model_copy(
            update={
                "citations": (
                    evidence.citations[0].model_copy(update={"text": "Invented approval"}),
                    *evidence.citations[1:],
                )
            }
        )
    elif change == "scope":
        evidence = evidence.model_copy(
            update={"context": evidence.context.model_copy(update={"region": "SG"})}
        )
    elif change == "omitted":
        evidence = evidence.model_copy(update={"citations": evidence.citations[:1]})
    elif change == "source":
        path = next(settings.policy_source_dir.glob("*.md"))
        path.write_text(
            path.read_text(encoding="utf-8") + "\nChanged after proposal.\n", encoding="utf-8"
        )
    if change == "source":
        assert not retriever.validate_evidence(selection, evidence)
    else:
        assert retriever.validate_evidence(selection, evidence) is (change == "none")
