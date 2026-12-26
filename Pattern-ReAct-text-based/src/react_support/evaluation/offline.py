"""Scripted text model for offline evaluation."""

import json
import re
from collections.abc import Sequence

from react_support.evaluation.schemas import ActionStep, ErrorStep, ScenarioTurn, TextStep
from react_support.llm.errors import GatewayError
from react_support.llm.schemas import ChatMessage, ChatResult, LLMError
from react_support.rag.schemas import PolicyChunk


class ScriptedEvaluationGateway:
    def __init__(self, chunks: Sequence[PolicyChunk]) -> None:
        self._citations = {}
        for chunk in chunks:
            self._citations.setdefault(chunk.section_key, chunk.chunk_id)
        self._steps = iter(())
        self.calls = 0
        self.remaining = 0

    def set_turn(self, turn: ScenarioTurn) -> None:
        if self.remaining:
            raise ValueError("The previous scripted model trajectory was not fully consumed.")
        self._steps = iter(turn.script)
        self.remaining = len(turn.script)

    def generate(self, messages: Sequence[ChatMessage]) -> ChatResult:
        self.calls += 1
        try:
            step = next(self._steps)
        except StopIteration:
            raise RuntimeError("Offline model script exhausted.") from None
        self.remaining -= 1
        if isinstance(step, ErrorStep):
            raise GatewayError(LLMError(code=step.code, message="Injected offline model failure."))
        if isinstance(step, ActionStep):
            text = f"Action: {step.name}\nAction Input: " + json.dumps(step.arguments)
        elif isinstance(step, TextStep):
            text = re.sub(
                r"\{\{cite:([^{}]+)\}\}",
                lambda match: self._citations[match[1]],
                step.text,
            )
            if step.kind == "final":
                text = "Final Answer: " + text
        else:
            raise TypeError("Unexpected evaluation script step.")
        return ChatResult(text=text, provider="deepseek", model="scripted-offline")
