from pathlib import Path

import pytest

from devops_rag.repositories.source_repository import SourceRepository

from .live_queries import CASES, _parser, _request

MANIFEST = Path(__file__).resolve().parents[2] / "data" / "sources.json"


def test_live_cases_reference_real_sources() -> None:
    sources = SourceRepository().load_manifest(MANIFEST).sources
    source_ids = {source.document_id for source in sources}
    expected = {source for case in CASES.values() for source in case.expected_sources}
    assert expected <= source_ids


def test_live_cases_have_valid_requests() -> None:
    assert all(_request(case).kubernetes_version == "1.35" for case in CASES.values())


def test_live_budget_defaults_to_five() -> None:
    assert _parser().parse_args([]).max_bailian_requests == 5


def test_live_budget_rejects_more_than_five() -> None:
    with pytest.raises(SystemExit):
        _parser().parse_args(["--max-bailian-requests", "6"])
