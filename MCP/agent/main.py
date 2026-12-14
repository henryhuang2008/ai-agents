"""Run the sample agent with uv run python -m agent.main."""

import asyncio
import sys

from pydantic import ValidationError

from agent.client import AgentError, answer_question

SAMPLE_QUESTION = "Why is order 10482 delayed, and when should it arrive?"


async def main() -> int:
    print(f"Question: {SAMPLE_QUESTION}")
    try:
        answer = await answer_question(SAMPLE_QUESTION)
    except (AgentError, ValidationError) as exc:
        if isinstance(exc, ValidationError):
            print(
                "Error: invalid configuration. Check agent/.env against agent/.env.example.",
                file=sys.stderr,
            )
        else:
            print(f"Error: {exc}", file=sys.stderr)
        return 1
    print(f"\nAnswer:\n{answer}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(asyncio.run(main()))
    except KeyboardInterrupt:
        print("\nStopped.", file=sys.stderr)
        raise SystemExit(130) from None
