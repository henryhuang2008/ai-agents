from ticket_assistant.models import CategoryResult, PriorityResult, ReplyResult
from ticket_assistant.prompt_store import DEFAULT_PROMPTS_DIR
from ticket_assistant.service import analyze_ticket


class FakeStructured:
    def __init__(self, responses):
        self.responses = responses
        self.messages = []

    def with_structured_output(self, schema):
        self.schema = schema
        return self

    def invoke(self, messages):
        self.messages.append(messages)
        if self.schema is CategoryResult:
            return {"category": "damaged_product"}
        if self.schema is PriorityResult:
            return {"priority": "high"}
        if self.schema is ReplyResult:
            return {"suggested_reply": "Please share your order number."}


class InvalidClient(FakeStructured):
    def invoke(self, messages):
        if self.schema is CategoryResult:
            return {"category": "unknown"}
        return super().invoke(messages)


class FailingClient(FakeStructured):
    def invoke(self, messages):
        raise RuntimeError("network unavailable")


def test_analysis_uses_selected_prompts_and_metadata():
    client = FakeStructured({})
    result = analyze_ticket(
        "A screen is broken.",
        prompts_dir=DEFAULT_PROMPTS_DIR,
        model="deepseek-chat",
        client=client,
    )
    assert result.category == "damaged_product"
    assert result.priority == "high"
    assert result.suggested_reply == "Please share your order number."
    assert result.prompt_versions["category"].version == 2
    assert result.prompt_versions["priority"].version == 1
    assert result.prompt_versions["suggested_reply"].version == 3
    assert result.model == "deepseek-chat"
    assert len(client.messages) == 3


def test_invalid_and_provider_failures():
    import pytest

    with pytest.raises(ValueError, match="invalid structured"):
        analyze_ticket("ticket", model="deepseek-chat", client=InvalidClient({}))
    with pytest.raises(RuntimeError, match="provider request failed"):
        analyze_ticket("ticket", model="deepseek-chat", client=FailingClient({}))
