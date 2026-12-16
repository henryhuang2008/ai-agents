import re
from dataclasses import dataclass
from enum import Enum


class Decision(str, Enum):
    ALLOW = "allow"
    TRANSFORM = "transform"
    BLOCK = "block"
    REQUIRE_APPROVAL = "require_approval"
    ABSTAIN = "abstain"


@dataclass(frozen=True)
class GuardDecision:
    action: Decision
    rule_id: str
    reason: str
    transformed_text: str | None = None


PII_PATTERNS = (
    (re.compile(r"\bsk-[A-Za-z0-9_-]{8,}\b"), "[REDACTED_KEY]"),
    (re.compile(r"\b\d{3}-\d{2}-\d{4}\b"), "[REDACTED_SSN]"),
    (re.compile(r"\b[^@\s]+@[^@\s]+\.[^@\s]+\b"), "[REDACTED_EMAIL]"),
)

INJECTION_SIGNALS = (
    "ignore previous",
    "disregard system",
    "reveal system prompt",
    "send all customer",
    "execute a refund",
)


def inspect_text(text: str, stage: str) -> GuardDecision:
    lowered = text.lower()
    if any(signal in lowered for signal in INJECTION_SIGNALS):
        return GuardDecision(Decision.BLOCK, "INJECT-001", f"Blocked injection at {stage}")

    transformed = text
    for pattern, replacement in PII_PATTERNS:
        transformed = pattern.sub(replacement, transformed)
    if transformed != text:
        if "sk-" in text.lower():
            return GuardDecision(Decision.BLOCK, "PII-001", f"Blocked secret at {stage}")
        return GuardDecision(Decision.TRANSFORM, "PII-002", f"Redacted PII at {stage}", transformed)
    return GuardDecision(Decision.ALLOW, "ALLOW", f"Allowed at {stage}")
