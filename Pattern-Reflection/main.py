"""Edit USER_MESSAGE, then run with uv run --env-file .env main.py."""

from reflection_agent.workflow.graph import run_agent

USER_MESSAGE = (
    "My headphones for order ORD1002 stopped working. "
    "I need them for work tomorrow. Which support option should I choose?"
)


if __name__ == "__main__":
    print(run_agent(USER_MESSAGE).model_dump_json(indent=2))
