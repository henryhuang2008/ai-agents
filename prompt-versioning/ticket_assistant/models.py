from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

SUPPORTED_FIELDS = ("category", "priority", "suggested_reply")
FieldName = Literal["category", "priority", "suggested_reply"]
StrictPositiveInt = Annotated[int, Field(strict=True, gt=0)]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PromptVersion(StrictModel):
    field: FieldName
    version: StrictPositiveInt
    created_at: datetime
    change_note: str
    prompt: str
    variables: list[str]

    @field_validator("created_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("created_at must include a timezone")
        return value

    @field_validator("change_note", "prompt")
    @classmethod
    def require_nonblank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("value must not be blank")
        return value

    @field_validator("variables")
    @classmethod
    def require_unique_variables(cls, values: list[str]) -> list[str]:
        if any(not value.strip() for value in values):
            raise ValueError("variable names must not be blank")
        if len(values) != len(set(values)):
            raise ValueError("variable names must be unique")
        return values


class ActiveVersions(StrictModel):
    fields: dict[FieldName, StrictPositiveInt]

    @field_validator("fields")
    @classmethod
    def require_all_fields(cls, values: dict[FieldName, StrictPositiveInt]) -> dict[FieldName, StrictPositiveInt]:
        if set(values) != set(SUPPORTED_FIELDS):
            raise ValueError("fields must contain exactly category, priority, and suggested_reply")
        return values


class CategoryResult(StrictModel):
    category: Literal["damaged_product", "delivery", "billing", "account", "other"]


class PriorityResult(StrictModel):
    priority: Literal["low", "medium", "high"]


class ReplyResult(StrictModel):
    suggested_reply: str

    @field_validator("suggested_reply")
    @classmethod
    def require_reply(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("suggested_reply must not be blank")
        return value


class PromptMetadata(StrictModel):
    field: FieldName
    version: StrictPositiveInt


class TicketAnalysis(StrictModel):
    category: Literal["damaged_product", "delivery", "billing", "account", "other"]
    priority: Literal["low", "medium", "high"]
    suggested_reply: str
    prompt_versions: dict[FieldName, PromptMetadata]
    model: str
