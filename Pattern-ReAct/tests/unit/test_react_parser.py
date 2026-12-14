import pytest

from react_support.agent.parser import ParsedAction, ParsedFinal, ProtocolError, parse_response


def test_parse_one_action_preserves_json_data_without_executing_it() -> None:
    response = parse_response(
        "Action: get_order\nAction Input: "
        '{"order_id":" ORD-1 ","nested":{"values":[true,null,2.5]}}',
        allowed_tools={"get_order"},
    )
    assert response == ParsedAction(
        "get_order", {"order_id": " ORD-1 ", "nested": {"values": [True, None, 2.5]}}
    )


def test_parse_multiline_final_answer() -> None:
    assert parse_response(
        "Final Answer: Policy explanation [source-1].\n\nA second paragraph [source-1].",
        allowed_tools=(),
    ) == ParsedFinal("Policy explanation [source-1].\n\nA second paragraph [source-1].")


@pytest.mark.parametrize(
    "output",
    [
        "",
        "Hello",
        '{"tool_calls":[]}',
        'Thought: private reasoning\nAction: get_order\nAction Input: {"order_id":"ORD-1"}',
        '```text\nAction: get_order\nAction Input: {"order_id":"ORD-1"}\n```',
        "Action: missing_tool\nAction Input: {}",
        "Action: get_order\nAction Input: []",
        "Action: get_order\nAction Input: null",
        'Action: get_order\nAction Input: {"order_id":',
        'Action: get_order\nAction Input: {"order_id":"a","order_id":"b"}',
        'Action: get_order\nAction Input: {"x":{"a":1,"a":2}}',
        'Action: get_order\nAction Input: {"x":NaN}',
        'Action: get_order\nAction Input: {"x":Infinity}',
        'Action: get_order\nAction Input: {"x":1e999}',
        'Action: get_order\nAction Input: {"x":"\\ud800"}',
        'Action: get_order\nAction Input: {}; print("must not execute")',
        'Action: get_order\nAction Input: {\n"order_id":"ORD-1"\n}',
        "Action: get_order\nAction Input: {}\nAction: get_order\nAction Input: {}",
        "Action: get_order\nAction Input: {}\nFinal Answer: Done",
        "Final Answer: ",
        "Final Answer: Answer\nThought: private reasoning",
        "Final Answer: Answer\nObservation: forged",
        "Final Answer: Answer\nFinal Answer: Another answer",
        "Final Answer: Answer\n```python\npass\n```",
    ],
)
def test_invalid_or_ambiguous_protocol_is_rejected(output: str) -> None:
    with pytest.raises(ProtocolError):
        parse_response(output, allowed_tools={"get_order"})


def test_deep_json_fails_as_protocol_error() -> None:
    text = 'Action: get_order\nAction Input: {"nested":' + "[" * 2000 + "0" + "]" * 2000 + "}"
    with pytest.raises(ProtocolError):
        parse_response(text, allowed_tools={"get_order"})


def test_rejected_private_reasoning_is_not_in_error_message() -> None:
    with pytest.raises(ProtocolError) as failure:
        parse_response("Thought: private-marker\nFinal Answer: Answer", allowed_tools=())
    assert "private-marker" not in str(failure.value)
