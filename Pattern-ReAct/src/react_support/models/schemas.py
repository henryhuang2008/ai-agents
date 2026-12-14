"""Shared validation building blocks for application data models."""

from datetime import UTC, datetime
from typing import Annotated

from pydantic import AfterValidator, AwareDatetime, BaseModel, ConfigDict, StringConstraints

NonEmptyStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


def _as_utc(value: datetime) -> datetime:
    return value.astimezone(UTC)


# Normalize instants before comparison, including across daylight-saving folds.
Timestamp = Annotated[AwareDatetime, AfterValidator(_as_utc)]


class ContractModel(BaseModel):
    """Reject unexpected fields and omit raw inputs from validation messages."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        str_strip_whitespace=True,
        hide_input_in_errors=True,
    )
