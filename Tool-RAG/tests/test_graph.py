from tool_rag.workflow import run_workflow


def test_missing_order_id_is_asked_before_lookup():
    result = run_workflow("Where is my package?")
    assert "order ID" in result["answer"]
    assert result["executed_tools"] == []


def test_out_of_scope_has_no_retrieval_or_execution():
    result = run_workflow("What are the best restaurants near me?")
    assert result["shortlist"] == []
    assert result["executed_tools"] == []
