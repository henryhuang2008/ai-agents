from tool_rag.retrieval import retrieve_tools


def test_worked_example_retrieves_both_tools():
    shortlist = retrieve_tools(
        "Did you receive my return for ORD-1042, and when will I get my refund?"
    )
    assert "get_return_status" in shortlist
    assert "get_refund_status" in shortlist


def test_exact_terms_and_paraphrases():
    assert "track_shipment" in retrieve_tools("Where is my package ORD-3003?")
    assert "check_return_eligibility" in retrieve_tools("Can I still send this back ORD-1042?")
    assert "get_refund_status" in retrieve_tools("Has the money gone back onto my card ORD-1042?")


def test_out_of_scope_returns_empty():
    assert retrieve_tools("What are the best restaurants near me?") == []
