"""Direct script: uv run python main.py "Where is ORD-1001?"."""

import sys
from collections.abc import Sequence

from pydantic import ValidationError

from routing_classification.core.config import load_settings
from routing_classification.core.schemas import ErrorDetail, WorkflowResult
from routing_classification.integrations.llm import LLMClient
from routing_classification.workflow import Application

HELP = """Usage: uv run python main.py "<request>"

Examples:
  "Where is order ORD-1001?"
  "Tell me about PROD-001 and explain the return policy."
  "Where is ORD-1001, what is PROD-001, and what is your shipping policy?"

Results: one JSON object showing classification, selected agents, tools, and answers.
Exit codes: 0 handled, 1 failure, 2 invalid input, 3 policy block.
"""


def main(argv: Sequence[str] | None = None) -> int:
    arguments = list(sys.argv[1:] if argv is None else argv)
    if arguments in (["--help"], ["-h"]):
        print(HELP, end="")
        return 0
    if len(arguments) != 1 or arguments[0].startswith("-") or not arguments[0].strip():
        result = WorkflowResult(
            status="failed",
            error=ErrorDetail(
                code="invalid_input", message="Provide one request. Use --help for usage."
            ),
        )
        code = 2
    else:
        try:
            settings = load_settings()
            result = Application(LLMClient(settings), settings).run(arguments[0])
            code = 3 if result.status == "blocked" else 1 if result.status == "failed" else 0
            if result.error and result.error.code == "invalid_input":
                code = 2
        except (ValidationError, ValueError):
            result = WorkflowResult(
                status="failed",
                error=ErrorDetail(code="configuration_error", message="Check LLM settings."),
            )
            code = 1
    print(result.model_dump_json())
    return code


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if callable(reconfigure):
            reconfigure(encoding="utf-8")
    raise SystemExit(main())
