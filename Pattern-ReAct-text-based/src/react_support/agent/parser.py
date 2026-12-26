"""Strict text-only ReAct parsing; model output is never executable code."""

import json
import math
import re
from collections.abc import Collection
from dataclasses import dataclass

from pydantic import JsonValue, TypeAdapter, ValidationError


class ProtocolError(ValueError):
    """Safe feedback: never include the rejected model output or private reasoning."""


@dataclass(frozen=True)
class ParsedAction:
    name: str
    arguments: dict[str, JsonValue]


@dataclass(frozen=True)
class ParsedFinal:
    answer: str


def parse_response(text: str, *, allowed_tools: Collection[str]) -> ParsedAction | ParsedFinal:
    try:
        text.encode("utf-8")
    except UnicodeError:
        raise ProtocolError("Return valid Unicode text in the documented protocol.") from None
    text = text.strip()
    action = re.fullmatch(r"Action: ([a-z][a-z0-9_]*)\r?\nAction Input: ([^\r\n]+)", text)
    if action:
        if action[1] not in allowed_tools:
            raise ProtocolError("Select a tool from the advertised read-only tools.")
        try:
            arguments = json.loads(
                action[2],
                object_pairs_hook=_unique_keys,
                parse_constant=_invalid_constant,
                parse_float=_finite_float,
            )
            if not isinstance(arguments, dict):
                raise ValueError("Arguments must be an object.")
            arguments = TypeAdapter(dict[str, JsonValue]).validate_python(arguments)
            json.dumps(arguments, ensure_ascii=False, allow_nan=False).encode("utf-8")
        except (ValueError, RecursionError, ValidationError):
            raise ProtocolError(
                "Action Input must be one valid JSON object with unique keys."
            ) from None
        return ParsedAction(action[1], arguments)
    if text.startswith("Final Answer: "):
        answer = text[len("Final Answer: ") :].strip()
        if (
            answer
            and not re.search(
                r"(?im)^\s*(Thought|Action|Action Input|Observation|Final Answer):", answer
            )
            and "```" not in answer
        ):
            return ParsedFinal(answer)
    raise ProtocolError(
        "Return exactly Action plus one-line JSON Action Input, or one Final Answer. "
        "Do not include Thought, Observation, multiple actions, or code fences."
    )


def _unique_keys(pairs: list[tuple[str, JsonValue]]) -> dict[str, JsonValue]:
    result: dict[str, JsonValue] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key.")
        result[key] = value
    return result


def _invalid_constant(value: str) -> None:
    raise ValueError("Non-finite JSON numbers are not allowed.")


def _finite_float(value: str) -> float:
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("Non-finite JSON numbers are not allowed.")
    return number
