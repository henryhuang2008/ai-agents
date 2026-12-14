from pathlib import Path
import importlib.util

import pytest
pytest.importorskip("psycopg")
from tests.integration.test_persistence import settings, ROOT

pytestmark = pytest.mark.postgres


def test_reproducible_matched_acceptance_cases(settings):
    spec = importlib.util.spec_from_file_location("acceptance_runner", ROOT / "scripts/evaluation/run_evaluation.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    report = module.evaluate(settings)
    assert report["accepted"]
    assert {row["case"] for row in report["cases"]} == {
        "without_memory", "first_incident", "with_memory", "candidate_release", "healthy_after_incident",
        "pause", "resume", "long_conversation",
    }
    assert all(row["backend"] == "fixture" and row["reported_input_tokens"] is None for row in report["cases"])
    assert report["comparison"]["memory_call_delta"] == 0
    assert report["comparison"]["memory_diagnostic_read_delta"] == 0
    assert next(row for row in report["cases"] if row["case"] == "resume")["diagnostic_reads"] == 0
