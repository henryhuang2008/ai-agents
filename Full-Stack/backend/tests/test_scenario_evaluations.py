"""Offline evidence preconditions for the three demo outcomes; no model-quality score."""

import pytest

from app.agent.tools.common import ToolContext
from app.agent.tools.deployments import list_deployments
from app.agent.tools.logs import search_logs
from app.agent.tools.metrics import get_service_health
from app.data.contracts import DeploymentQuery, HealthQuery, LogQuery
from db.seeding import dataset_id
from tests import test_agent as fixtures
from tests.test_agent import WINDOW

seeded = fixtures.seeded


@pytest.mark.parametrize(
    "scenario", ["faulty-deployment", "database-slowdown", "insufficient-evidence"]
)
def test_expected_incident_evidence_is_present_and_distinguishable(
    session_factory, seeded, scenario
):
    scope = {"service": "checkout-api", "environment": "production", "time_range": WINDOW}
    with session_factory() as db:
        context = ToolContext(db, dataset_id(scenario))
        releases = list_deployments(context, DeploymentQuery.model_validate(scope)).items
        logs = search_logs(context, LogQuery.model_validate(scope)).items
        health = get_service_health(context, HealthQuery.model_validate(scope))
        metrics = {item.metric_name: item for item in health.metrics}
        codes = {item.error_code for item in logs}
        if scenario == "faulty-deployment":
            assert len(releases) == 1
            assert releases[0].config_changes["DB_POOL_SIZE"] == {"before": 20, "after": 5}
            assert "DB_POOL_TIMEOUT" in codes
            assert (
                metrics["db_connections_active"].latest.value
                == metrics["db_connections_max"].latest.value
            )
            assert metrics["db_query_duration_p95"].maximum.value <= 50
            assert all(
                item.occurred_at > releases[0].deployed_at
                for item in logs
                if item.error_code == "DB_POOL_TIMEOUT"
            )
        elif scenario == "database-slowdown":
            assert not releases and "DB_QUERY_SLOW" in codes and "DB_POOL_TIMEOUT" not in codes
            assert (
                metrics["db_query_duration_p95"].latest.value
                > metrics["db_query_duration_p95"].first.value * 10
            )
            assert (
                metrics["db_connections_active"].latest.value
                < metrics["db_connections_max"].latest.value
            )
        else:
            assert not releases and "UPSTREAM_TIMEOUT" in codes
            assert "db_query_duration_p95" in health.missing_metrics
            assert len(health.missing_metrics) >= 4
            assert any("drop" in item.message.lower() for item in logs)
