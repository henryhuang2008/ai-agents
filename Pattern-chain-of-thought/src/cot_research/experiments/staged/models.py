"""Public, auditable outputs for each reasoning stage."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class StageOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EvidenceSelection(StageOutput):
    row_ids: list[str] = Field(min_length=1, max_length=100)
    narrative_ids: list[str] = Field(default_factory=list, max_length=20)
    limitations: list[str] = Field(default_factory=list, max_length=20)


class Calculation(StageOutput):
    key: str = Field(pattern=r"^[A-Za-z_][A-Za-z0-9_]{0,63}$")
    operation: Literal["sum", "subtract", "max_abs"]
    operands: list[str] = Field(min_length=1, max_length=100)


class CalculationPlan(StageOutput):
    calculations: list[Calculation] = Field(default_factory=list, max_length=40)
    notes: list[str] = Field(default_factory=list, max_length=20)


class VerificationCheck(StageOutput):
    check: str
    status: Literal["pass", "fail", "unknown"]
    evidence_ids: list[str] = Field(default_factory=list, max_length=20)


class Verification(StageOutput):
    verdict: Literal["pass", "revise", "insufficient_evidence"]
    checks: list[VerificationCheck] = Field(min_length=1, max_length=20)
    issues: list[str] = Field(default_factory=list, max_length=20)
