"""Start with `uv run python main.py`; edit the research request below."""

import sys
from pathlib import Path

from plan_and_execute.agent.runner import run_research
from plan_and_execute.config import ConfigurationError, load_settings
from plan_and_execute.llm.roles import build_role_models
from plan_and_execute.models import ResearchRequest
from plan_and_execute.reporting import print_progress, write_artifacts
from plan_and_execute.tools.search import FixtureSources, WebSources

PROJECT_ROOT = Path(__file__).resolve().parent
RESEARCH_REQUEST = ResearchRequest(
    goal=(
        "Compare hosted and self-hosted vector search for a small Python team. "
        "Cover operations, data control, costs, and a recommendation with explicit assumptions."
    ),
    constraints=["Prefer primary sources", "Flag facts that cannot be verified"],
    seed_urls=[],
)


def main() -> int:
    try:
        settings = load_settings(PROJECT_ROOT / ".env")
        roles = build_role_models(settings)
        key = settings.brave_search_api_key
        adapter = (
            FixtureSources()
            if settings.research_source_mode == "fixture"
            else WebSources(key.get_secret_value() if key else None)
        )
    except ConfigurationError as exc:
        print(str(exc), file=sys.stderr)
        print("Configure the selected provider keys and model IDs in .env.", file=sys.stderr)
        return 2
    except Exception:
        print(
            "Startup failed; check provider configuration and packaged research data.",
            file=sys.stderr,
        )
        return 2
    print("Plan-and-Execute research agent")
    print(f"Source mode: {adapter.description()['notice']}")
    print(f"Role models: {roles.assignments()}")
    try:
        state, budget = run_research(
            RESEARCH_REQUEST, roles, adapter, settings, on_event=print_progress
        )
        directory = write_artifacts(
            state, budget, roles, adapter.description(), PROJECT_ROOT / "outputs"
        )
        print(f"Brief status: {state.brief.status if state.brief else 'partial'}")
        print(f"Artifacts: {directory}")
        print(f"Counts: {budget.counts()}")
        if state.terminal_reason == "interrupted":
            return 130
        return 0 if state.brief and state.brief.status in {"complete", "clarification"} else 1
    except KeyboardInterrupt:
        return 130
    except Exception:
        print("Research output could not be saved; check the output directory.", file=sys.stderr)
        return 1
    finally:
        adapter.close()


if __name__ == "__main__":
    raise SystemExit(main())
