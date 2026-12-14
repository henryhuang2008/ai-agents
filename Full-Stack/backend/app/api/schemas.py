import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    SecretStr,
    field_validator,
    model_validator,
)

from app.data.contracts import Contract, Environment, Slug, TimeRange


class LoginRequest(BaseModel):
    email: EmailStr
    password: SecretStr = Field(min_length=1, max_length=256)


class UserResponse(BaseModel):
    id: uuid.UUID
    email: str
    csrf_token: str


class InvestigationScope(Contract):
    dataset_id: uuid.UUID
    service: Slug
    environment: Environment
    time_range: TimeRange


class InvestigationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    prompt: str = Field(min_length=10, max_length=4000)
    mode: Literal["foundation", "agent"] = "foundation"
    scope: InvestigationScope | None = None

    @model_validator(mode="after")
    def check_scope(self) -> "InvestigationCreate":
        if (self.mode == "agent") != (self.scope is not None):
            raise ValueError(
                "AI investigations require an explicit scope; foundation checks do not use one"
            )
        return self

    @field_validator("prompt")
    @classmethod
    def clean_prompt(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 10:
            raise ValueError("Describe the incident in at least 10 characters")
        return value


class InvestigationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    prompt: str
    status: str
    result: str | None
    created_at: datetime
    updated_at: datetime
    mode: str
    report: dict[str, Any] | None
    error_code: str | None
    provider: str | None
    model: str | None
    parent_id: uuid.UUID | None
    request_id: str | None
    dataset_id: uuid.UUID | None
    environment: str | None
    window_start: datetime | None
    window_end: datetime | None


class EventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    sequence: int
    type: str
    schema_version: int
    payload: dict[str, Any]
    created_at: datetime


class MessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    role: str
    content: str
    status: str
    created_at: datetime


class EvidenceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: uuid.UUID
    evidence_ref: str
    source_type: str
    snapshot: dict[str, Any]


class ApprovalDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    decision: Literal["approve", "reject"]
    proposal_hash: str = Field(pattern=r"^[a-f0-9]{64}$")
    note: str = Field(default="", max_length=1000)


class FollowUp(BaseModel):
    model_config = ConfigDict(extra="forbid")
    content: str = Field(min_length=10, max_length=2000)

    @field_validator("content", mode="before")
    @classmethod
    def trim_content(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value


class EscalateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reason: str = Field(min_length=10, max_length=2000)

    @field_validator("reason", mode="before")
    @classmethod
    def trim_reason(cls, value: Any) -> Any:
        return value.strip() if isinstance(value, str) else value
