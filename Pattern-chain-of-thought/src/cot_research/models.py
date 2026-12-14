"""Validated records shared across all experiment conditions."""
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Answer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    answer: str
    values: dict[str, Decimal] = Field(default_factory=dict)
    period: str
    unit: str
    citations: list[str]
    limitations: str


class Question(BaseModel):
    id: str
    ticker: str
    split: Literal["development", "validation", "test"]
    family: Literal["extraction", "reconciliation", "attribution", "interpretation", "sufficiency"]
    prompt: str
    expected: dict[str, Decimal]
    tolerance: Decimal
    period: str
    unit: str = "USD millions"
    required_evidence: list[str]
    reference_review: str = "automated_source_crosscheck; financial interpretation provisional"


class ToolArguments(BaseModel):
    model_config = ConfigDict(extra="forbid")
    operation: Literal["sum", "subtract"]
    values: list[Decimal] = Field(min_length=1, max_length=40)
