"""Matched, reproducible developer evaluation. Fixture backend by default; no CLI."""

import json
from pathlib import Path
import sys
import time

from context_engineering.config import Settings
from context_engineering import __version__
from context_engineering.contracts import InvestigationInput, TaskIdentity, new_id
from context_engineering.investigation.service import load_scenario, run_incident_service
from context_engineering.storage.postgres import task_key
from context_engineering.storage.runtime import open_persistent_runtime
from context_engineering.tools.diagnostics import Diagnostics

USE_LIVE_MODEL = False
BASELINE_RELEASE_ID = None
CANDIDATE_RELEASE_ID = None
REPORT_PATH = Path("data/evaluations/latest.json")

# Set before cases run. These check the prototype pipeline, not general model quality.
THRESHOLDS = {"required_tools": 3, "valid_source_fraction": 1.0,
              "false_resolution_count": 0, "minimum_recalled_memories": 1,
              "maximum_extra_investigation_calls": 0, "maximum_repeated_diagnostic_reads": 0}


class CountedDiagnostics(Diagnostics):
    def __init__(self, base_url):
        super().__init__(base_url)
        self.reads = []

    def execute(self, name, arguments):
        self.reads.append(name)
        return super().execute(name, arguments)


def evaluate(settings=None, *, live=False, baseline_release_id=None, candidate_release_id=None):
    settings = settings if settings is not None else Settings()
    owner = new_id("evaluation")
    project = "acceptance"
    rows = []

    def case(label, scenario="leaky", *, memory=True, release_id=None, original=None, pause=False, local_settings=None):
        chosen = (local_settings or settings).model_copy(update={"prompt_release_id": release_id})
        request = original or InvestigationInput(
            mode="start", request_id=new_id("request"), request="Investigate checkout connection timeouts",
            identity=TaskIdentity(owner_id=owner, project_id=project, thread_id=new_id("thread"), task_id=new_id("task")),
        )
        if live:
            model = None
        else:
            # A developer-only fixture; never presented as evidence of live model behavior.
            from tests.fixtures.chat import FixtureModel
            model = FixtureModel(scenario)
        started = time.perf_counter()
        with run_incident_service(load_scenario(scenario)) as server:
            with open_persistent_runtime(chosen, adapter=model) as runtime:
                diagnostics = CountedDiagnostics(server.base_url)
                state = runtime.run(request, diagnostics, memory_enabled=memory,
                                    pause_after_diagnostics=pause)
                traces = runtime.persistence.database.connection.execute(
                    "SELECT * FROM context_memory.call_traces WHERE owner_id=%s AND project_id=%s AND run_id=%s ORDER BY created_at",
                    (owner, project, request.run_id),
                ).fetchall()
                calls = list(runtime.adapter.calls)
                if state["status"] == "completed":
                    known = {(ref.kind, ref.source_id) for ref in state["evidence"]}
                    cited = [ref for finding in state["report"].findings for ref in finding.sources]
                    valid_sources = bool(cited) and all((ref.kind, ref.source_id) in known for ref in cited)
                else:
                    valid_sources = True
                record = {"case": label, "scenario": scenario, "backend": "deepseek" if live else "fixture",
                    "status": state["status"], "release_id": state.get("prompt_release_id"),
                    "tools": len(set(state["successful_tools"])), "valid_sources": valid_sources,
                    "false_resolution": state.get("report") is not None and state["report"].outcome == "resolved",
                    "recalled_memories": len(state["selected_memory_ids"]), "llm_calls": len(calls),
                    "diagnostic_reads": len(diagnostics.reads),
                    "repeated_diagnostic_reads": len(diagnostics.reads) - len(set(diagnostics.reads)),
                    "failed_checkouts_observed": next(item["data"]["timed_out_requests"] for item in state["observations"] if item["tool"] == "read_connections"),
                    "input_bound_total": sum(trace["metadata"]["input_bound"] for trace in traces),
                    "reported_input_tokens": sum((trace["usage"] or {}).get("input_tokens", 0) for trace in traces) if live else None,
                    "reported_output_tokens": sum((trace["usage"] or {}).get("output_tokens", 0) for trace in traces) if live else None,
                    "within_budget": all(trace["metadata"]["input_bound"] <= chosen.context_input_tokens for trace in traces),
                    "elapsed_seconds": round(time.perf_counter() - started, 4)}
                rows.append(record)
        return request, state

    case("without_memory", memory=False, release_id=baseline_release_id)
    seed, seed_state = case("first_incident", release_id=baseline_release_id)
    case("with_memory", release_id=baseline_release_id)
    case("candidate_release", release_id=candidate_release_id)
    case("healthy_after_incident", "healthy", release_id=candidate_release_id)
    paused, _ = case("pause", release_id=candidate_release_id, pause=True)
    case("resume", release_id=candidate_release_id, original=InvestigationInput(mode="resume", identity=paused.identity))
    followup = InvestigationInput(mode="start", identity=seed.identity.model_copy(update={"task_id": new_id("task")}),
                                 request_id=new_id("request"), request=seed.request)
    case("long_conversation", original=followup, release_id=candidate_release_id,
         local_settings=settings.model_copy(update={"recent_message_limit": 3, "summary_trigger_tokens": 1000}))
    baseline = next(row for row in rows if row["case"] == "without_memory")
    warm = next(row for row in rows if row["case"] == "with_memory")
    accepted = (all((row["status"] == "waiting" or row["tools"] == THRESHOLDS["required_tools"])
                    and row["valid_sources"] and row["within_budget"] for row in rows)
                and sum(row["false_resolution"] for row in rows) == THRESHOLDS["false_resolution_count"]
                and warm["recalled_memories"] >= THRESHOLDS["minimum_recalled_memories"]
                and all(row["repeated_diagnostic_reads"] <= THRESHOLDS["maximum_repeated_diagnostic_reads"] for row in rows)
                and warm["llm_calls"] <= baseline["llm_calls"] + THRESHOLDS["maximum_extra_investigation_calls"])
    return {"accepted": accepted, "application_version": __version__, "owner_id": owner, "thresholds": THRESHOLDS, "cases": rows,
        "comparison": {"memory_call_delta": warm["llm_calls"] - baseline["llm_calls"],
                       "memory_diagnostic_read_delta": warm["diagnostic_reads"] - baseline["diagnostic_reads"],
                       "memory_failed_checkout_delta": warm["failed_checkouts_observed"] - baseline["failed_checkouts_observed"],
                       "memory_input_bound_delta": warm["input_bound_total"] - baseline["input_bound_total"]},
        "limitations": ["Fixtures verify application behavior, not model quality or reasoning improvement.",
                        "Source membership is measured; it does not prove the truth of every generated sentence.",
                        "Byte bounds are conservative estimates, not billed tokens. Live API usage is reported separately.",
                        "No automatic cost/performance improvement is claimed; small local timings are observational."]}


def main():
    report = evaluate(live=USE_LIVE_MODEL, baseline_release_id=BASELINE_RELEASE_ID,
                      candidate_release_id=CANDIDATE_RELEASE_ID)
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    if not report["accepted"]:
        raise RuntimeError("evaluation thresholds were not met")


if __name__ == "__main__":
    # Direct file execution adds this script's folder to sys.path. Fixtures live at the repository root.
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    main()
