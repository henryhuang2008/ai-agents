import json
import shutil
import uuid
from pathlib import Path

import pytest
from pydantic import ValidationError
from sqlalchemy import func, insert, select
from sqlalchemy.exc import IntegrityError

from app.agent.tools.common import ToolContext, ToolInputError
from app.agent.tools.deployments import list_deployments
from app.agent.tools.logs import search_logs
from app.agent.tools.metrics import get_service_health
from app.agent.tools.runbooks import search_runbooks
from app.core.config import ROOT
from app.data.contracts import (
    DeploymentQuery,
    HealthQuery,
    LogQuery,
    MetricSeed,
    RunbookQuery,
    Scenario,
    TimeRange,
)
from db.models import (
    ApplicationLog,
    Dataset,
    Deployment,
    MetricSample,
    Runbook,
    RunbookChunk,
)
from db.seeding import dataset_id, read_scenario, seed_scenario
from ingest.chunking import MAX_CHUNK_CHARS, chunk_markdown
from ingest.indexer import ingest_directory

SLUGS = ("faulty-deployment", "database-slowdown", "insufficient-evidence")
WINDOW = {"start": "2026-12-04T05:55:00Z", "end": "2026-12-04T06:15:00Z"}
ARGS = {"service": "checkout-api", "environment": "production", "time_range": WINDOW}


def count(db, model):
    return db.scalar(select(func.count()).select_from(model))


@pytest.fixture
def data_db(session_factory):
    with session_factory.begin() as db:
        for slug in SLUGS:
            seed_scenario(db, read_scenario(ROOT / "data/scenarios" / slug / "scenario.json"))
    with session_factory() as db:
        yield db


@pytest.fixture
def runbook_source(tmp_path):
    target = tmp_path / "runbooks"
    shutil.copytree(ROOT / "data/runbooks", target)
    return target


def context(db, slug="faulty-deployment", collection="company"):
    return ToolContext(db, dataset_id(slug), collection)


def test_seed_idempotency_reset_isolation_and_stable_references(data_db):
    counts = [
        count(data_db, model) for model in (Dataset, Deployment, ApplicationLog, MetricSample)
    ]
    original = search_logs(context(data_db), LogQuery(**ARGS)).items[0].evidence_ref
    scenario = read_scenario(ROOT / "data/scenarios/faulty-deployment/scenario.json")
    assert seed_scenario(data_db, scenario).status == "unchanged"
    changed = scenario.model_copy(update={"title": "Updated demonstration title"})
    with pytest.raises(ValueError, match="--reset"):
        seed_scenario(data_db, changed)
    other_ids = set(
        data_db.scalars(select(Deployment.id).where(Deployment.dataset_id == dataset_id(SLUGS[1])))
    )
    seed_scenario(data_db, changed, reset=True)
    assert counts == [
        count(data_db, model) for model in (Dataset, Deployment, ApplicationLog, MetricSample)
    ]
    assert search_logs(context(data_db), LogQuery(**ARGS)).items[0].evidence_ref == original
    assert other_ids == set(
        data_db.scalars(select(Deployment.id).where(Deployment.dataset_id == dataset_id(SLUGS[1])))
    )


def test_deployment_filtering_and_exclusive_end(data_db):
    result = list_deployments(context(data_db), DeploymentQuery(**ARGS))
    assert len(result.items) == 1
    assert result.items[0].config_changes["DB_POOL_SIZE"] == {"before": 20, "after": 5}
    assert not list_deployments(context(data_db, SLUGS[1]), DeploymentQuery(**ARGS)).items
    staging = list_deployments(
        context(data_db), DeploymentQuery(**{**ARGS, "environment": "staging"})
    )
    assert [r.version for r in staging.items] == ["v1.9.0-rc1"]
    payments = list_deployments(
        context(data_db), DeploymentQuery(**{**ARGS, "service": "payments-api"})
    )
    assert [r.version for r in payments.items] == ["v2.3.0"]
    excluded = {**ARGS, "time_range": {"start": WINDOW["start"], "end": "2026-12-04T06:00:00Z"}}
    assert not list_deployments(context(data_db), DeploymentQuery(**excluded)).items


def test_log_scope_keywords_limits_and_literal_queries(data_db):
    hits = search_logs(context(data_db), LogQuery(**ARGS, query="DB_POOL_TIMEOUT", limit=2))
    assert len(hits.items) == 2 and hits.truncated
    assert all(row.deployment_ref and row.level == "ERROR" for row in hits.items)
    assert not search_logs(
        context(data_db, SLUGS[1]), LogQuery(**ARGS, query="DB_POOL_TIMEOUT")
    ).items
    assert (
        len(
            search_logs(
                context(data_db, SLUGS[1]), LogQuery(**ARGS, query="DB_QUERY_SLOW", level="WARN")
            ).items
        )
        == 4
    )
    for query in ("STAGING_ONLY", "%", "' OR 1=1 --"):
        assert not search_logs(context(data_db), LogQuery(**ARGS, query=query)).items
    assert len(search_logs(context(data_db), LogQuery(**ARGS, query="req-pool-1")).items) == 1


def test_health_observed_windows_and_missing_data(data_db):
    result = get_service_health(context(data_db), HealthQuery(**ARGS))
    metrics = {item.metric_name: item for item in result.metrics}
    assert result.missing_metrics == []
    assert metrics["http_error_ratio"].latest.value == 0.18
    assert metrics["http_error_ratio"].sample_count == 6
    assert metrics["http_error_ratio"].first.value == 0.001
    assert metrics["db_connections_max"].minimum.value == 5
    assert metrics["db_query_duration_p95"].maximum.value == 45
    assert "no overall p95" in result.coverage_note
    missing = get_service_health(context(data_db, SLUGS[2]), HealthQuery(**ARGS))
    assert "db_connections_max" in missing.missing_metrics
    assert len(missing.metrics) == 2
    partial = {
        **ARGS,
        "time_range": {"start": "2026-12-04T06:04:00Z", "end": "2026-12-04T06:04:30Z"},
    }
    assert get_service_health(context(data_db), HealthQuery(**partial)).metrics == []


def test_metric_series_remain_separate_and_samples_are_bounded(data_db):
    template = data_db.scalar(
        select(MetricSample).where(
            MetricSample.dataset_id == dataset_id(SLUGS[0]),
            MetricSample.metric_name == "db_connections_active",
        )
    )
    data_db.add(
        MetricSample(
            dataset_id=template.dataset_id,
            source_key="different-region",
            service_id=template.service_id,
            environment=template.environment,
            window_start=template.window_start,
            window_seconds=60,
            metric_name=template.metric_name,
            unit="count",
            value=2,
            labels={"region": "demo-west"},
        )
    )
    data_db.flush()
    result = get_service_health(
        context(data_db), HealthQuery(**ARGS, metric_names=["db_connections_active"])
    )
    assert len(result.metrics) == 2
    assert {tuple(m.labels.items()) for m in result.metrics} == {
        (("region", "demo-east"),),
        (("region", "demo-west"),),
    }
    data_db.execute(
        insert(MetricSample),
        [
            {
                "dataset_id": template.dataset_id,
                "source_key": f"capacity-{n}",
                "service_id": template.service_id,
                "environment": template.environment,
                "window_start": template.window_start,
                "window_seconds": 60,
                "metric_name": template.metric_name,
                "unit": "count",
                "value": 1,
                "labels": {},
            }
            for n in range(5001)
        ],
    )
    with pytest.raises(ToolInputError, match="Too many metric samples"):
        get_service_health(context(data_db), HealthQuery(**ARGS))


def test_tool_scope_is_backend_owned(data_db):
    with pytest.raises(ValidationError):
        DeploymentQuery(**ARGS, dataset_id=str(dataset_id(SLUGS[1])))
    with pytest.raises(ToolInputError, match="dataset"):
        list_deployments(ToolContext(data_db, uuid.uuid4()), DeploymentQuery(**ARGS))
    with pytest.raises(ToolInputError, match="Unknown service"):
        search_logs(context(data_db), LogQuery(**{**ARGS, "service": "unknown-service"}))


def test_database_rejects_cross_dataset_deployment_link(data_db):
    deployment = data_db.scalar(
        select(Deployment).where(Deployment.dataset_id == dataset_id(SLUGS[1]))
    )
    with pytest.raises(IntegrityError), data_db.begin_nested():
        data_db.add(
            ApplicationLog(
                dataset_id=dataset_id(SLUGS[0]),
                source_key="wrong-link",
                service_id=deployment.service_id,
                environment=deployment.environment,
                occurred_at=deployment.deployed_at,
                level="ERROR",
                message="Invalid link",
                deployment_id=deployment.id,
                attributes={},
            )
        )
        data_db.flush()


@pytest.mark.parametrize(
    "window",
    [
        {"start": "2026-12-04T06:00:00", "end": WINDOW["end"]},
        {"start": WINDOW["end"], "end": WINDOW["start"]},
        {"start": WINDOW["start"], "end": "2026-12-06T06:00:00Z"},
    ],
)
def test_invalid_time_ranges(window):
    with pytest.raises(ValidationError):
        TimeRange.model_validate(window)


def test_invalid_metrics_and_source_references():
    original = read_scenario(ROOT / "data/scenarios/faulty-deployment/scenario.json")
    metric = original.metrics[0].model_dump()
    for changes in (
        {"unit": "ms"},
        {"value": 1.2},
        {"value": float("nan")},
        {"value": float("inf")},
    ):
        with pytest.raises(ValidationError):
            MetricSeed.model_validate({**metric, **changes})
    payload = original.model_dump()
    payload["logs"][0]["deployment_key"] = "missing-deployment"
    with pytest.raises(ValidationError):
        Scenario.model_validate(payload)
    assert (ROOT / "backend/tests/fixtures/expected_diagnoses.json").is_file()
    raw = json.loads((ROOT / "data/scenarios/faulty-deployment/scenario.json").read_text())
    assert "expected_diagnosis" not in raw
    raw["expected_diagnosis"] = "must not be ingested"
    with pytest.raises(ValidationError):
        Scenario.model_validate(raw)


def test_ingestion_is_repeatable_and_updates_without_duplicates(data_db, runbook_source):
    report = ingest_directory(data_db, runbook_source)
    assert report.created == 3 and not report.errors
    original_count = count(data_db, RunbookChunk)
    rerun = ingest_directory(data_db, runbook_source)
    assert rerun.unchanged == 3 and count(data_db, RunbookChunk) == original_count
    before = search_runbooks(
        context(data_db), RunbookQuery(query="connection exhaustion", service="checkout-api")
    )
    assert before.items and all(len(hit.content) <= MAX_CHUNK_CHARS for hit in before.items)
    path = runbook_source / "database-connection-exhaustion.md"
    path.write_text(
        path.read_text()
        + "\n## Extra guidance\nConnection exhaustion needs reviewed capacity evidence.\n"
    )
    updated = ingest_directory(data_db, runbook_source)
    assert updated.updated == 1 and updated.unchanged == 2 and not updated.errors
    assert count(data_db, Runbook) == 3
    assert count(data_db, RunbookChunk) == original_count + 1
    assert ingest_directory(data_db, runbook_source).unchanged == 3


def test_runbook_search_filters_and_evidence(data_db, runbook_source):
    ingest_directory(data_db, runbook_source)
    hits = search_runbooks(
        context(data_db),
        RunbookQuery(
            query="connection exhaustion", service="checkout-api", tags=["database"], limit=1
        ),
    )
    assert hits.truncated and len(hits.items) == 1
    assert hits.items[0].title == "Database connection exhaustion"
    assert hits.items[0].evidence_ref.endswith(hits.items[0].content_hash)
    assert not Path(hits.items[0].source_path).is_absolute()
    assert not search_runbooks(
        context(data_db), RunbookQuery(query="connection exhaustion", service="payments-api")
    ).items
    assert search_runbooks(
        context(data_db), RunbookQuery(query="rollback", service="payments-api")
    ).items
    assert not search_runbooks(
        context(data_db),
        RunbookQuery(query="rollback", service="checkout-api", tags=["not-present"]),
    ).items
    assert not search_runbooks(
        context(data_db, collection="another-company"),
        RunbookQuery(query="rollback", service="checkout-api"),
    ).items
    with pytest.raises(ToolInputError):
        search_runbooks(context(data_db), RunbookQuery(query="%%%", service="checkout-api"))


def test_invalid_runbook_preserves_index_and_blocks_pruning(data_db, runbook_source):
    ingest_directory(data_db, runbook_source)
    path = runbook_source / "database-connection-exhaustion.md"
    old_count = count(data_db, RunbookChunk)
    previous = data_db.scalar(
        select(Runbook.content_hash).where(Runbook.source_key == "database-connection-exhaustion")
    )
    valid = path.read_text()
    path.write_text("Broken metadata\n")
    report = ingest_directory(data_db, runbook_source, prune=True)
    assert report.errors and report.removed == 0
    assert count(data_db, Runbook) == 3 and count(data_db, RunbookChunk) == old_count
    path.write_text(valid.replace('services = ["checkout-api"]', 'services = ["unknown-service"]'))
    report = ingest_directory(data_db, runbook_source, prune=True)
    assert report.errors and count(data_db, RunbookChunk) == old_count
    assert (
        data_db.scalar(
            select(Runbook.content_hash).where(
                Runbook.source_key == "database-connection-exhaustion"
            )
        )
        == previous
    )


def test_pruning_is_explicit_and_collection_scoped(data_db, runbook_source):
    ingest_directory(data_db, runbook_source)
    ingest_directory(data_db, runbook_source, collection="another-company")
    (runbook_source / "deployment-rollback.md").unlink()
    assert ingest_directory(data_db, runbook_source).removed == 0
    assert count(data_db, Runbook) == 6
    assert ingest_directory(data_db, runbook_source, prune=True).removed == 1
    assert count(data_db, Runbook) == 5
    assert (
        data_db.scalar(
            select(func.count()).select_from(Runbook).where(Runbook.collection == "another-company")
        )
        == 3
    )


def test_duplicate_ids_and_empty_sources_are_not_reconciled(data_db, runbook_source, tmp_path):
    ingest_directory(data_db, runbook_source)
    original = (runbook_source / "deployment-rollback.md").read_text()
    (runbook_source / "duplicate.md").write_text(original)
    report = ingest_directory(data_db, runbook_source, prune=True)
    assert report.errors and count(data_db, Runbook) == 3
    empty = tmp_path / "empty"
    empty.mkdir()
    assert ingest_directory(data_db, empty, prune=True).errors
    assert ingest_directory(data_db, tmp_path / "missing", prune=True).errors
    assert count(data_db, Runbook) == 3


def test_chunking_respects_fences_and_long_sections():
    chunks = chunk_markdown(
        "# Guide\n## Checks\n```text\n# literal example\n```\n" + "connection evidence " * 250
    )
    assert all(chunk.heading == "Guide / Checks" for chunk in chunks)
    assert all(0 < len(chunk.content) <= MAX_CHUNK_CHARS for chunk in chunks)
    assert "# literal example" in chunks[0].content
    with pytest.raises(ValueError, match="Unclosed"):
        chunk_markdown("# Guide\n```text\nunfinished")
