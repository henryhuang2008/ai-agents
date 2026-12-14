"""Shared, JSON-serializable contracts. Persistence is implemented in later stages."""

from datetime import datetime, timezone
from typing import Annotated, Literal
from uuid import uuid4
from hashlib import sha256

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Identifier = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")]
NonEmpty = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Sha256 = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex}"


def stable_id(prefix: str, identity: "TaskIdentity", key: str) -> str:
    value = "\0".join([identity.owner_id, identity.project_id, identity.thread_id, identity.task_id, key])
    return f"{prefix}_{sha256(value.encode()).hexdigest()}"


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True, validate_default=True)


class Scope(Contract):
    owner_id: Identifier
    project_id: Identifier


class TaskIdentity(Scope):
    thread_id: Identifier
    task_id: Identifier


class SourceReference(Contract):
    kind: Literal["event", "artifact"]
    source_id: Identifier


class PromptReference(Contract):
    name: Identifier
    version: Annotated[str, StringConstraints(pattern=r"^\d+\.\d+\.\d+$")]
    content_hash: Sha256


class ArtifactReference(Contract):
    artifact_id: Identifier
    relative_path: NonEmpty
    content_hash: Sha256
    byte_count: Annotated[int, Field(ge=0)]


class InvestigationInput(Contract):
    """Python runner input: resuming must not append the original request again."""

    identity: TaskIdentity
    run_id: Identifier = Field(default_factory=lambda: new_id("run"))
    mode: Literal["start", "resume"]
    request_id: Identifier | None = None
    request: NonEmpty | None = None

    @model_validator(mode="after")
    def validate_request(self) -> "InvestigationInput":
        if self.mode == "start" and (self.request_id is None or self.request is None):
            raise ValueError("start requires a stable request_id and request")
        if self.mode == "resume" and (self.request_id is not None or self.request is not None):
            raise ValueError("resume must not resubmit a request or request_id")
        return self
