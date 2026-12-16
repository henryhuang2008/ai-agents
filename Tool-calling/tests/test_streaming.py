from io import StringIO
from uuid import uuid4

import pytest
from langchain_core.messages import AIMessageChunk

from agent_app.streaming import ToolProgressHandler, StreamRenderer, stream_agent


def message_part(message):
    return {"type": "messages", "data": (message, {})}


class FakeAgent:
    def __init__(self, parts):
        self.parts = parts
        self.stream_options = None

    def stream(self, input, *, config, stream_mode, version):
        self.stream_options = (input, config, stream_mode, version)
        callback = config["callbacks"][0]
        run_ids = [uuid4(), uuid4()]
        for run_id in run_ids:
            callback.on_tool_start({"name": "find_location"}, "", run_id=run_id)
        callback.on_tool_start(
            {"name": "find_location"}, "", run_id=run_ids[0]
        )
        for part in self.parts:
            yield part
        for run_id in run_ids:
            callback.on_tool_end({"locations": []}, run_id=run_id)
        callback.on_tool_end({"locations": []}, run_id=run_ids[0])


def test_streams_only_text_and_reports_one_tool_progress_per_run():
    output = StringIO()
    agent = FakeAgent(
        [
            message_part(AIMessageChunk(content="Forecast: ")),
            message_part(
                AIMessageChunk(
                    content="",
                    tool_call_chunks=[
                        {
                            "name": "get_forecast",
                            "args": '{"secret":"not printable"}',
                            "id": "call-1",
                            "index": 0,
                        }
                    ],
                )
            ),
            message_part(
                AIMessageChunk(content=[{"type": "text", "text": "rain likely."}])
            ),
        ]
    )

    stream_agent(agent, "Will it rain?", recursion_limit=8, output=output)

    result = output.getvalue()
    assert "Forecast: " in result
    assert "rain likely." in result
    assert "Searching for the location" in result
    assert result.count("Searching for the location") == 2
    assert result.count("[Tool] Done.") == 2
    assert "not printable" not in result
    assert result.index("Searching for the location") < result.index("Forecast: ")
    assert agent.stream_options[2:] == ("messages", "v2")
    assert agent.stream_options[1]["recursion_limit"] == 8


def test_tool_failure_and_completion_are_rendered_once():
    output = StringIO()
    handler = ToolProgressHandler(StreamRenderer(output))
    run_id = uuid4()

    handler.on_tool_start({"name": "get_forecast"}, "", run_id=run_id)
    handler.on_tool_end({"error": "unavailable"}, run_id=run_id)
    handler.on_tool_error(RuntimeError("failure"), run_id=run_id)

    assert output.getvalue().count("Fetching the forecast") == 1
    assert output.getvalue().count("could not be completed") == 1
    assert "unavailable" not in output.getvalue()


def test_interrupted_stream_marks_partial_answer_incomplete():
    class InterruptedAgent:
        def stream(self, input, *, config, stream_mode, version):
            yield message_part(AIMessageChunk(content="partial"))
            raise KeyboardInterrupt

    output = StringIO()
    with pytest.raises(KeyboardInterrupt):
        stream_agent(InterruptedAgent(), "question", recursion_limit=4, output=output)

    assert "partial" in output.getvalue()
    assert "Response incomplete: interrupted" in output.getvalue()


def test_failed_stream_marks_partial_answer_then_surfaces_error():
    class FailedAgent:
        def stream(self, input, *, config, stream_mode, version):
            yield message_part(AIMessageChunk(content="partial"))
            raise RuntimeError("model failed")

    output = StringIO()
    with pytest.raises(RuntimeError, match="model failed"):
        stream_agent(FailedAgent(), "question", recursion_limit=4, output=output)

    assert "Response incomplete: an error occurred" in output.getvalue()
