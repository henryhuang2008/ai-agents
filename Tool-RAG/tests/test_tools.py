from tool_rag.catalog import (
    check_return_eligibility,
    get_refund_status,
    get_return_status,
)


def test_worked_example_links_return_and_refund():
    returned = get_return_status.invoke({"order_id": "ORD-1042"})
    refunded = get_refund_status.invoke({"order_id": "ORD-1042"})
    assert returned["returns"][0]["return_id"] == "RET-204"
    assert refunded["refund"]["linked_return_id"] == "RET-204"
    assert refunded["refund"]["status"] == "pending"
    assert refunded["refund"]["estimated_issue_date"] is None


def test_known_pending_refund_is_distinct_from_missing_refund():
    known = get_refund_status.invoke({"order_id": "ORD-1042"})
    missing = get_refund_status.invoke({"order_id": "ORD-5005"})
    assert known["status"] == "ok"
    assert missing["status"] == "missing_record"


def test_unknown_order_is_distinct():
    returned = get_return_status.invoke({"order_id": "ORD-9999"})
    assert returned["status"] == "unknown_order"


def test_multiple_returns_are_reported_as_ambiguous():
    refunded = get_refund_status.invoke({"order_id": "ORD-4004"})
    assert refunded["status"] == "ambiguous"
    assert {item["linked_return_id"] for item in refunded["refunds"]} == {"RET-401", "RET-402"}


def test_delivery_and_return_eligibility():
    eligibility = check_return_eligibility.invoke({"order_id": "ORD-3003"})
    assert eligibility["eligible"] is False
