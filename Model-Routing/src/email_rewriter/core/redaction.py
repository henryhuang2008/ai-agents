"""Mask email addresses and common phone formats before model calls."""

import re

from email_rewriter.core.settings import Settings

_EMAIL = re.compile(r"[\w.!#$%&'*+/=?^`{|}~-]+@(?:[\w-]+\.)+[\w-]+")
_PHONE = re.compile(
    r"(?<![a-zA-Z0-9_+])(?:\+\d{1,3}[ .\-\u00a0]?)?"
    r"(?:\(\d{2,4}\)|\d{2,4})(?:[ .\-\u00a0]?\d{2,4}){1,3}"
    r"(?![a-zA-Z0-9_])"
)
_DATE = re.compile(r"(?:\d{4}[.-]\d{1,2}[.-]\d{1,2}|\d{1,2}[.-]\d{1,2}[.-]\d{4})")


def redact_draft(draft: str, settings: Settings) -> str:
    def mask_phone(match: re.Match[str]) -> str:
        value = match.group()
        digits = sum(character.isdecimal() for character in value)
        if not 7 <= digits <= 15 or _DATE.fullmatch(value):
            return value
        if value.isdecimal() and digits < 10:
            return value
        return settings.phone_placeholder

    masked = _EMAIL.sub(settings.email_placeholder, draft)
    return _PHONE.sub(mask_phone, masked)
