import pytest

from ticket_assistant.models import PromptVersion
from ticket_assistant.rendering import render_prompt


def prompt(text: str, variables: list[str] | None = None) -> PromptVersion:
    return PromptVersion(
        field="category",
        version=1,
        created_at="2026-01-10T09:00:00+08:00",
        change_note="Test",
        prompt=text,
        variables=variables if variables is not None else ["ticket_text"],
    )


def test_renders_unicode_multiline_and_template_like_ticket_text():
    ticket = "Unicode: 你好\nText: {{ do_not_render }}"
    rendered = render_prompt(prompt("Ticket:\n{{ ticket_text }}"), {"ticket_text": ticket})
    assert rendered.endswith(ticket)


def test_missing_input_and_declaration_mismatch():
    with pytest.raises(ValueError, match="missing template inputs"):
        render_prompt(prompt("Ticket: {{ ticket_text }}"), {})
    with pytest.raises(ValueError, match="variable mismatch"):
        render_prompt(prompt("Ticket: {{ ticket_text }}", ["other"]), {"other": "x"})


def test_malformed_template():
    with pytest.raises(ValueError, match="malformed Jinja2"):
        render_prompt(prompt("Ticket: {% if %}"), {"ticket_text": "x"})
