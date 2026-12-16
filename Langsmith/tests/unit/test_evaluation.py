from support_assistant.evaluation.evaluation import evaluate_case


def test_evaluator_separates_source_and_facts() -> None:
    case = {
        "id": "refund",
        "category": "refund",
        "expected_facts": ["duplicate", "refund"],
        "source_ids": ["billing-refunds"],
    }
    score = evaluate_case(
        case,
        "A duplicate charge may qualify for refund review.",
        [{"document_id": "billing-refunds"}],
    )
    assert score["source_presence"] is True
    assert score["grounded"] is True
