from support_assistant.observability.redaction import redact


def test_redacts_email_card_and_api_key() -> None:
    text = "Email user@example.com card 4242-4242-4242-4242 key sk-1234567890"
    redacted = redact(text)
    assert "user@example.com" not in redacted
    assert "4242" not in redacted
    assert "sk-" not in redacted
