import json
import shutil
from datetime import UTC, date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from react_support.config import PROJECT_ROOT
from react_support.services.clock import BusinessClock, FixedClock
from react_support.services.repositories import (
    FixtureDataError,
    load_fixture_repositories,
)


@pytest.fixture
def clock(instant: datetime) -> BusinessClock:
    return BusinessClock(FixedClock(instant), ZoneInfo("Asia/Shanghai"))


@pytest.fixture
def fixture_dir(tmp_path: Path) -> Path:
    destination = tmp_path / "fixtures"
    shutil.copytree(PROJECT_ROOT / "data/fixtures", destination)
    return destination


def test_fixture_files_cover_planned_scenarios(clock: BusinessClock) -> None:
    repositories = load_fixture_repositories(clock=clock)
    assert repositories.reference_time == datetime(2026, 12, 7, 10, tzinfo=UTC)
    assert repositories.orders.get_order("ORD-1001").delivered_at.date() == date(2026, 12, 6)
    assert repositories.orders.get_order("ORD-1002").purchased_at.month == 10
    assert len(repositories.orders.get_order("ORD-1003").items) == 2
    assert repositories.orders.get_order("ORD-1004").customer_id == "CUST-002"
    assert repositories.orders.get_order("ORD-1006").purchased_at.month == 6
    assert repositories.orders.get_order("ORD-1007").delivered_at is None
    assert repositories.orders.get_order("ORD-1008").region == "SG"
    assert repositories.inventory.get_inventory("MIC-404") is None


def test_default_fixture_paths_are_independent_of_working_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, clock: BusinessClock
) -> None:
    monkeypatch.chdir(tmp_path)
    repositories = load_fixture_repositories(clock=clock)
    assert repositories.orders.get_order("ORD-1001") is not None
    relative = load_fixture_repositories(clock=clock, fixture_dir=Path("data/fixtures"))
    assert relative.orders.get_order("ORD-1001") is not None
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize(
    ("filename", "collection"),
    [
        ("orders.json", "orders"),
        ("inventory.json", "inventory"),
        ("delivery_estimates.json", "rules"),
    ],
)
def test_duplicate_fixture_identities_are_rejected(
    filename: str, collection: str, fixture_dir: Path, clock: BusinessClock
) -> None:
    path = fixture_dir / filename
    data = json.loads(path.read_text(encoding="utf-8"))
    data[collection].append(data[collection][0])
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(FixtureDataError, match="duplicate identifiers"):
        load_fixture_repositories(fixture_dir=fixture_dir, clock=clock)


@pytest.mark.parametrize(
    "content",
    [
        "not-json-private-fixture-data",
        "{}",
        '{"synthetic":false}',
        '{"synthetic":true,"reference_time":"2026-12-07","orders":[]}',
    ],
)
def test_invalid_fixtures_fail_without_echoing_contents(
    content: str, fixture_dir: Path, clock: BusinessClock
) -> None:
    (fixture_dir / "orders.json").write_text(content, encoding="utf-8")
    with pytest.raises(FixtureDataError) as failure:
        load_fixture_repositories(fixture_dir=fixture_dir, clock=clock)
    assert "orders.json" in str(failure.value)
    assert "private-fixture-data" not in str(failure.value)


def test_missing_fixture_file_has_clear_failure(fixture_dir: Path, clock: BusinessClock) -> None:
    (fixture_dir / "inventory.json").unlink()
    with pytest.raises(FixtureDataError, match="inventory.json"):
        load_fixture_repositories(fixture_dir=fixture_dir, clock=clock)


def test_invalid_delivery_range_is_rejected(fixture_dir: Path, clock: BusinessClock) -> None:
    path = fixture_dir / "delivery_estimates.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["rules"][0]["minimum_days"] = 8
    data["rules"][0]["maximum_days"] = 2
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(FixtureDataError, match="delivery_estimates.json"):
        load_fixture_repositories(fixture_dir=fixture_dir, clock=clock)
