"""Incremental, user-facing rendering for LangChain agent streams."""

from collections.abc import Iterator, Mapping
from typing import Protocol, TextIO
import sys
from uuid import UUID

from langchain_core.callbacks import BaseCallbackHandler


class StreamableAgent(Protocol):
    def stream(
        self,
        input: Mapping[str, object],
        *,
        config: Mapping[str, object],
        stream_mode: str,
        version: str,
    ) -> Iterator[object]: ...


class StreamRenderer:
    def __init__(self, output: TextIO | None = None) -> None:
        self._output = sys.stdout if output is None else output
        self._line_open = False

    def text(self, value: str) -> None:
        if not value:
            return
        self._output.write(value)
        self._output.flush()
        self._line_open = not value.endswith("\n")

    def progress(self, message: str) -> None:
        if self._line_open:
            self._output.write("\n")
        self._output.write(message + "\n")
        self._output.flush()
        self._line_open = False

    def incomplete(self, reason: str) -> None:
        if self._line_open:
            self._output.write("\n")
        self._output.write(f"[Response incomplete: {reason}]\n")
        self._output.flush()
        self._line_open = False

    def finish(self) -> None:
        if self._line_open:
            self._output.write("\n")
            self._output.flush()
            self._line_open = False


class ToolProgressHandler(BaseCallbackHandler):
    """Render one start and one outcome per LangChain tool run."""

    _TOOL_LABELS = {
        "find_location": "Searching for the location",
        "get_forecast": "Fetching the forecast",
    }

    def __init__(self, renderer: StreamRenderer) -> None:
        self._renderer = renderer
        self._started: set[UUID] = set()
        self._finished: set[UUID] = set()

    def on_tool_start(
        self,
        serialized: dict[str, object],
        input_str: str,
        *,
        run_id: UUID,
        **kwargs: object,
    ) -> None:
        name = serialized.get("name")
        label = self._TOOL_LABELS.get(name) if isinstance(name, str) else None
        if label is None or run_id in self._started:
            return
        self._started.add(run_id)
        self._renderer.progress(f"[Tool] {label}...")

    def on_tool_end(
        self,
        output: object,
        *,
        run_id: UUID,
        **kwargs: object,
    ) -> None:
        if run_id not in self._started or run_id in self._finished:
            return
        self._finished.add(run_id)
        if isinstance(output, Mapping) and "error" in output:
            self._renderer.progress("[Tool] Request could not be completed.")
        else:
            self._renderer.progress("[Tool] Done.")

    def on_tool_error(
        self,
        error: BaseException,
        *,
        run_id: UUID,
        **kwargs: object,
    ) -> None:
        if run_id not in self._started or run_id in self._finished:
            return
        self._finished.add(run_id)
        self._renderer.progress("[Tool] Failed.")


def _text_from_message(message: object) -> str:
    content = getattr(message, "content", None)
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ""
    text = []
    for block in content:
        if not isinstance(block, Mapping) or block.get("type") != "text":
            continue
        value = block.get("text")
        if isinstance(value, str):
            text.append(value)
    return "".join(text)


def _message_from_part(part: object) -> object | None:
    if not isinstance(part, Mapping) or part.get("type") != "messages":
        return None
    data = part.get("data")
    if isinstance(data, tuple) and data:
        return data[0]
    return None


def stream_agent(
    agent: StreamableAgent,
    question: str,
    *,
    recursion_limit: int,
    output: TextIO | None = None,
) -> None:
    renderer = StreamRenderer(output)
    callbacks = ToolProgressHandler(renderer)
    try:
        for part in agent.stream(
            {"messages": [{"role": "user", "content": question}]},
            config={"recursion_limit": recursion_limit, "callbacks": [callbacks]},
            stream_mode="messages",
            version="v2",
        ):
            message = _message_from_part(part)
            if message is not None:
                renderer.text(_text_from_message(message))
    except KeyboardInterrupt:
        renderer.incomplete("interrupted")
        raise
    except Exception:
        renderer.incomplete("an error occurred")
        raise
    renderer.finish()
