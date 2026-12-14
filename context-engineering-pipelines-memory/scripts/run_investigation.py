"""Main entry point: investigate the local checkout service and save its memories.

Run this file after setup. It starts and stops the incident service automatically.
Change REQUEST for your question; select SCENARIO="healthy" for a healthy checkout.
To continue a saved task, change MODE to "resume" and keep SESSION_PATH.
"""

from pathlib import Path

from context_engineering.investigation.runner import run_investigation

SCENARIO = "leaky"  # "leaky" or "healthy"; JSON settings are bundled in the package.
REQUEST = "Investigate checkout timeouts using configuration, pool diagnostics, and logs. Do not change the service."
MODE = "start"
SESSION_PATH = Path("data/last_investigation.json")
PAUSE_AFTER_DIAGNOSTICS = False


def main() -> None:
    run = run_investigation(
        mode=MODE, scenario_name=SCENARIO, session_path=SESSION_PATH,
        request_text=REQUEST, pause_after_diagnostics=PAUSE_AFTER_DIAGNOSTICS,
    )
    result = run.state
    print("Status:", result["status"])
    print("Session receipt:", run.session_path)
    if result.get("report") is not None:
        print(result["report"].model_dump_json(indent=2))
    if result.get("extraction") is not None:
        print(result["extraction"].model_dump_json(indent=2))
    print("Backend:", run.backend)
    print("Model:", run.model_configuration.model)
    print("Thinking:", run.model_configuration.thinking)
    print("LLM calls this attempt:", len(run.calls))
    for call in run.calls:
        print(f"Call: {call.purpose}; attempts={call.attempts}; usage={call.usage}")
    print("Collected diagnostics:", ", ".join(sorted(set(result["successful_tools"]))))
    print("Prompt release:", result.get("prompt_release_id"))
    print("Memories selected:", len(result.get("selected_memory_ids", [])))
    print("Memories saved:", len(result.get("saved_memory_ids", [])))
    print("Summary coverage:", result["summary"].first_sequence, result["summary"].last_sequence)
    print("History, checkpoints, evidence, scoped memories, and redacted call traces are durable.")


if __name__ == "__main__":
    main()
