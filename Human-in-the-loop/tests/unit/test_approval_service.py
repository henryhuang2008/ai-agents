from hitl.service.support import extract_order_id


def test_extract_order_id() -> None:
    assert extract_order_id("Check order ORDER-123 for me") == "ORDER-123"


def test_extract_order_id_is_case_insensitive() -> None:
    assert extract_order_id("Check order order-456") == "ORDER-456"


def test_extract_order_id_requires_order_id() -> None:
    assert extract_order_id("Check my order status") is None
