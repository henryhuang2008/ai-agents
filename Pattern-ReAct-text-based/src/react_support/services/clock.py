"""Explicit clocks make date-sensitive business behavior repeatable."""

from dataclasses import dataclass
from datetime import UTC, date, datetime
from typing import Protocol
from zoneinfo import ZoneInfo


class Clock(Protocol):
    def now(self) -> datetime:
        """Return a timezone-aware instant."""
        ...


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(UTC)


@dataclass(frozen=True)
class FixedClock:
    instant: datetime

    def __post_init__(self) -> None:
        _require_aware(self.instant)

    def now(self) -> datetime:
        return self.instant


@dataclass(frozen=True)
class BusinessClock:
    clock: Clock
    timezone: ZoneInfo

    def now(self) -> datetime:
        instant = self.clock.now()
        _require_aware(instant)
        return instant.astimezone(self.timezone)

    def today(self) -> date:
        return self.now().date()


def _require_aware(instant: datetime) -> None:
    if instant.tzinfo is None or instant.utcoffset() is None:
        raise ValueError("Clocks must return timezone-aware instants.")
