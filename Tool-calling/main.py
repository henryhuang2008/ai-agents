"""Run one sample weather question through the streaming agent."""

from openai import APIError
from langgraph.errors import GraphRecursionError

from agent_app.agent import build_agent
from agent_app.config import ConfigurationError, load_settings
from agent_app.clients.http import JsonApiClient
from agent_app.streaming import stream_agent
from agent_app.services.weather import WeatherService

SAMPLE_QUESTION = "Will I need an umbrella in Shanghai, China tomorrow?"


def main() -> int:
    try:
        settings = load_settings()
    except ConfigurationError as exc:
        print(f"Configuration error: {exc}")
        return 2

    try:
        with JsonApiClient(
            connect_timeout=settings.http_connect_timeout_seconds,
            read_timeout=settings.http_read_timeout_seconds,
            max_attempts=settings.http_max_attempts,
            max_retry_wait=settings.http_max_retry_wait_seconds,
        ) as client:
            service = WeatherService(client, settings)
            agent = build_agent(settings, service)
            stream_agent(
                agent,
                SAMPLE_QUESTION,
                recursion_limit=settings.agent_recursion_limit,
            )
    except KeyboardInterrupt:
        print("\nRun interrupted.")
        return 130
    except GraphRecursionError:
        print("\nAgent stopped after reaching its execution limit.")
        return 1
    except APIError as exc:
        print(
            "\nDeepSeek request failed "
            f"({type(exc).__name__}). Check the API key, account limits, and network."
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
