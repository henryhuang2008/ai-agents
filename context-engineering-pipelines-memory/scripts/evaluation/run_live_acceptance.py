"""Opt-in live check of memory across conversations, summaries, and stale facts."""

import json
from pathlib import Path

from context_engineering.config import Settings
from context_engineering.contracts import InvestigationInput, TaskIdentity, new_id
from context_engineering.investigation.service import load_scenario, run_incident_service
from context_engineering.storage.runtime import open_persistent_runtime
from context_engineering.storage.postgres import task_key
from context_engineering.tools.diagnostics import Diagnostics


def main():
    settings = Settings()
    owner = new_id("live_acceptance")
    first_thread, second_thread = new_id("thread"), new_id("thread")
    report = {"owner_id": owner, "cases": []}
    for name, scenario, thread in [
        ("first_incident", "leaky", first_thread),
        ("new_conversation_with_memory", "leaky", second_thread),
        ("summary_and_changed_facts", "healthy", second_thread),
    ]:
        chosen = settings.model_copy(update={"summary_trigger_tokens": 1000, "recent_message_limit": 3}) if scenario == "healthy" else settings
        request = InvestigationInput(mode="start", request_id=new_id("request"), request="Investigate checkout connection timeouts",
            identity=TaskIdentity(owner_id=owner, project_id="acceptance", thread_id=thread, task_id=new_id("task")))
        print("Running live case:", name, flush=True)
        with run_incident_service(load_scenario(scenario)) as server:
            with open_persistent_runtime(chosen) as runtime:
                state = runtime.run(request, Diagnostics(server.base_url))
                traces = runtime.persistence.database.connection.execute(
                    "SELECT * FROM context_memory.call_traces WHERE (owner_id,project_id,thread_id,task_id)=(%s,%s,%s,%s) ORDER BY created_at",
                    task_key(request.identity),
                ).fetchall()
                row = {"case": name, "scenario": scenario, "status": state["status"],
                    "outcome": state["report"].outcome, "summary": state["report"].summary,
                    "retrieved_memories": len(state["selected_memory_ids"]), "saved_memories": len(state["saved_memory_ids"]),
                    "summary_coverage": [state["summary"].first_sequence, state["summary"].last_sequence],
                    "release_id": state["prompt_release_id"], "calls": len(runtime.adapter.calls),
                    "input_tokens": sum((trace["usage"] or {}).get("input_tokens", 0) for trace in traces),
                    "output_tokens": sum((trace["usage"] or {}).get("output_tokens", 0) for trace in traces),
                    "max_input_bound": max(trace["metadata"]["input_bound"] for trace in traces),
                    "token_calibration": [{"purpose": trace["purpose"], "bound": trace["metadata"]["input_bound"],
                        "reported": (trace["usage"] or {}).get("input_tokens")} for trace in traces]}
                assert row["max_input_bound"] <= chosen.context_input_tokens
                if name == "new_conversation_with_memory":
                    assert row["retrieved_memories"] >= 1
                if scenario == "healthy":
                    assert row["summary_coverage"][1] is not None
                    connections = next(item["data"] for item in state["observations"] if item["tool"] == "read_connections")
                    assert connections["timed_out_requests"] == 0
                assert row["outcome"] != "resolved"
                report["cases"].append(row)
                path = Path("data/evaluations/live_acceptance.json")
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(json.dumps(report, indent=2), encoding="utf-8")
                print(json.dumps(row, indent=2), flush=True)
    print("Live acceptance passed; report: data/evaluations/live_acceptance.json")


if __name__ == "__main__":
    main()
