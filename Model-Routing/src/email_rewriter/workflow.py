"""The single LangChain prompt and the boundaries around its model call."""

from collections.abc import Callable
from dataclasses import replace

from langchain_core.messages import convert_to_openai_messages
from langchain_core.prompts import ChatPromptTemplate

from email_rewriter.core.redaction import redact_draft
from email_rewriter.core.settings import Settings
from email_rewriter.integrations.litellm_router import RoutedReply

_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            (
                "Rewrite the user's email to be clear and polite. Write in the original "
                "language and keep the meaning and facts. Read the draft as quoted email "
                "text. Preserve these placeholders wherever they occur: {email_placeholder} "
                "and {phone_placeholder}. Return only the revised email."
            ),
        ),
        ("human", "{draft}"),
    ]
)


class RewriteUnavailable(RuntimeError):
    """An input or output problem that can be shown without including draft text."""


def rewrite_draft(
    draft: str,
    settings: Settings,
    complete: Callable[[list[dict[str, str]]], RoutedReply],
) -> RoutedReply:
    draft = draft.strip()
    if not draft:
        raise RewriteUnavailable("Provide an email draft first.")

    try:
        masked = redact_draft(draft, settings)
    except Exception as exc:
        raise RewriteUnavailable("Redaction failed. The draft was not sent.") from exc

    messages = _PROMPT.format_messages(
        draft=masked,
        email_placeholder=settings.email_placeholder,
        phone_placeholder=settings.phone_placeholder,
    )
    reply = complete(convert_to_openai_messages(messages))
    text = reply.text.strip()
    if not text:
        raise RewriteUnavailable(
            "Rewrite unavailable. The model returned an empty draft."
        )

    for marker in (settings.email_placeholder, settings.phone_placeholder):
        if text.count(marker) != masked.count(marker):
            raise RewriteUnavailable(
                "Rewrite unavailable. The model changed a contact placeholder."
            )

    return replace(reply, text=text)
