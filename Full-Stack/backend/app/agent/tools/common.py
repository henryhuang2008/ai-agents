import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from db.models import Dataset, Service


class ToolInputError(ValueError):
    """Safe, actionable tool failure; never contains database credentials."""


@dataclass(frozen=True)
class ToolContext:
    """Created by the backend, never supplied as model tool arguments."""

    db: Session
    dataset_id: uuid.UUID
    runbook_collection: str = "company"

    def service_id(self, name: str) -> uuid.UUID:
        if self.db.get(Dataset, self.dataset_id) is None:
            raise ToolInputError("Selected dataset does not exist; seed it before investigating")
        identifier = self.db.scalar(select(Service.id).where(Service.name == name))
        if identifier is None:
            raise ToolInputError("Unknown service")
        return identifier


class Evidence(BaseModel):
    model_config = ConfigDict(extra="forbid")
    evidence_ref: str
    source_type: str


class ToolResult[T: BaseModel](BaseModel):
    items: list[T]
    truncated: bool = False


def aware(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def source_ref(context: ToolContext, kind: str, key: str) -> str:
    return f"dataset:{context.dataset_id}/{kind}:{key}"
