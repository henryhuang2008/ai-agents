import sys

import main
from ticket_assistant.models import CategoryResult, PriorityResult, ReplyResult


class FakeStructured:
    def __init__(self, responses=None):
        self.responses = responses or {}

    def with_structured_output(self, schema):
        self.schema = schema
        return self

    def invoke(self, messages):
        if self.schema is CategoryResult:
            return {"category": "damaged_product"}
        if self.schema is PriorityResult:
            return {"priority": "high"}
        if self.schema is ReplyResult:
            return {"suggested_reply": "Please share your order number."}


def test_main_rejects_blank_ticket(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["main.py", "--ticket", "   "])
    assert main.main(["--ticket", "   "]) == 1


def test_main_conflicting_inputs():
    import pytest

    with pytest.raises(SystemExit):
        main.main(["--ticket", "hello", "--ticket-file", "examples/ticket.txt"])


def test_main_offline_success_and_project_relative_prompt(capsys):
    assert main.main(["--ticket", "My screen is broken"], client=FakeStructured({})) == 0
    output = capsys.readouterr().out
    assert '"category": "damaged_product"' in output
    assert '"version": 2' in output
