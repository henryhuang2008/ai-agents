import json
from copy import deepcopy
from pathlib import Path

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from context_engineering.llm.contracts import ModelCallRecord


class FixtureModel:
    backend = "fixture"

    def __init__(self, scenario):
        self.data = json.loads((Path(__file__).parent / f"{scenario}.json").read_text())
        self.calls = []
        self.seen_messages = []
        self.repeat_calls = False

    def invoke(self, messages, *, purpose, tools=None, json_mode=False):
        self.seen_messages.append(list(messages))
        self.calls.append(ModelCallRecord(backend="fixture", purpose=purpose, model="scripted-fixture", attempts=1))
        if tools:
            start = 0
            for index, message in enumerate(messages):
                if isinstance(message, HumanMessage):
                    try:
                        if "request" in json.loads(message.content):
                            start = index
                    except (ValueError, TypeError):
                        pass
            if self.repeat_calls or not any(isinstance(message, ToolMessage) for message in messages[start:]):
                return AIMessage(content="", tool_calls=deepcopy(self.data["tool_calls"]))
            return AIMessage(content=self.data["agent_final"])
        assert json_mode
        if purpose == "summary":
            for message in reversed(messages):
                if isinstance(message, HumanMessage):
                    try:
                        payload = json.loads(message.content)
                        if "summary_events" in payload:
                            text = payload["previous_summary"] + " " + " ".join(item["content"][:80] for item in payload["summary_events"])
                            return AIMessage(content=json.dumps({"text": text[-1500:] or "Previous diagnostic discussion"}))
                    except (ValueError, TypeError):
                        pass
            raise AssertionError("summary fixture did not receive source events")
        context = None
        for message in reversed(messages):
            if isinstance(message, HumanMessage):
                try:
                    value = json.loads(message.content)
                    if isinstance(value, dict) and "observations" in value:
                        context = value
                        break
                except (ValueError, TypeError):
                    pass
        assert context is not None

        def expand(value):
            if isinstance(value, list):
                return [expand(item) for item in value]
            if isinstance(value, dict):
                return {key: expand(item) for key, item in value.items()}
            if value == "$identity":
                return context["identity"]
            if value == "$scope":
                return {key: context["identity"][key] for key in ["owner_id", "project_id"]}
            if isinstance(value, str) and value.startswith("$source:"):
                name = value.split(":", 1)[1]
                return next(item["source"] for item in context["observations"] if item["tool"] == name)
            return value

        return AIMessage(content=json.dumps(expand(deepcopy(self.data[purpose]))))
