from support_assistant.retrieval.index import LocalIndex, deterministic_embed


DOCUMENTS = [
    {"id": "refund", "title": "Refund", "policy_version": "2026-01", "effective_date": "2026-01-01", "text": "duplicate charge billing error refund review"},
    {"id": "cancel", "title": "Cancel", "policy_version": "2026-01", "effective_date": "2026-01-01", "text": "cancellation stops renewal end billing period"},
]


def test_retrieval_ranks_matching_fixture() -> None:
    index = LocalIndex(DOCUMENTS, deterministic_embed, "deterministic-local", 256)
    result = index.search("refund for duplicate charge", limit=1)
    assert result[0]["document_id"] == "refund"


def test_incompatible_index_is_rejected() -> None:
    index = LocalIndex(DOCUMENTS, deterministic_embed, "deterministic-local", 256)
    try:
        index.validate("another-model", 1024)
        assert False, "incompatible index should be rejected"
    except ValueError as exc:
        assert "rebuild required" in str(exc)
