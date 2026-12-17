"""Run a retail case through the supervisor and its specialist subagents."""

import sys

from pydantic import ValidationError

from multi_agent_supervisor.adapters.fixtures import reference_case
from multi_agent_supervisor.agents.runtime import InvestigationError
from multi_agent_supervisor.application import run_case
from multi_agent_supervisor.settings import Settings


def main() -> None:
    try:
        settings = Settings()
    except ValidationError as exc:
        fields = ", ".join(".".join(map(str, error["loc"])) for error in exc.errors())
        print(f"Invalid environment settings: {fields}.", file=sys.stderr)
        raise SystemExit(1) from None
    if (
        settings.deepseek_api_key is None
        or not settings.deepseek_api_key.get_secret_value().strip()
    ):
        print(
            "Set DEEPSEEK_API_KEY in .env before running the supervisor.",
            file=sys.stderr,
        )
        raise SystemExit(1)

    case = reference_case()
    print(
        f"Starting supervisor for case {case.case_id} using {settings.model_alias!r}.", flush=True
    )
    try:
        result = run_case(case, settings=settings, on_progress=lambda text: print(text, flush=True))
    except InvestigationError as exc:
        print(f"Case investigation stopped: {exc}", file=sys.stderr)
        raise SystemExit(1) from None
    except Exception as exc:
        print(
            f"Case investigation failed ({type(exc).__name__}). "
            "Check the last reported subagent, provider configuration, and execution limits.",
            file=sys.stderr,
        )
        raise SystemExit(1) from None

    print(f"\nCase state: {result.state.value}")
    for name, specialist in result.specialists.items():
        print(f"\n{name.value.capitalize()} findings:")
        for finding in specialist.findings:
            print(f"- {finding}")
        for uncertainty in specialist.uncertainties:
            print(f"- Uncertainty: {uncertainty}")
        for missing in specialist.missing_inputs:
            print(f"- Missing input: {missing}")
    print(f"\nSupervisor recommendation: {result.proposal.outcome.value}")
    print(result.proposal.rationale)
    print(f"Policy decision: {result.policy.outcome.value}: {result.policy.reason}")
    print(f"Model calls: {result.model_calls}")
    print("Investigation finished. No refund or replacement has been executed.")


if __name__ == "__main__":
    main()
