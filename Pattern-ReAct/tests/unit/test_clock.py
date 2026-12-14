from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

import pytest

from react_support.services.clock import BusinessClock, FixedClock


def test_fixed_clock_uses_business_date_across_midnight() -> None:
    instant = datetime(2026, 12, 7, 17, tzinfo=UTC)
    clock = BusinessClock(FixedClock(instant), ZoneInfo("Asia/Shanghai"))
    assert clock.today() == date(2026, 12, 8)
    assert clock.now().hour == 1
    assert clock.clock.now() == instant


def test_fixed_clock_rejects_naive_instant() -> None:
    with pytest.raises(ValueError, match="timezone-aware"):
        FixedClock(datetime(2026, 12, 7))


def test_business_clock_rejects_naive_custom_clock() -> None:
    class NaiveClock:
        def now(self) -> datetime:
            return datetime(2026, 12, 7)

    with pytest.raises(ValueError, match="timezone-aware"):
        BusinessClock(NaiveClock(), ZoneInfo("Asia/Shanghai")).today()
