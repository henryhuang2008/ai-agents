# Python agent implementation plan

## Scope and status

This document records the implementation and verified integration contracts. Stages 1–8 are complete except for the explicitly pending live DeepSeek integration checks in `todo.md`.

User-shared API directory: [public-apis/public-apis on GitHub](https://github.com/public-apis/public-apis). Use this reference to discover and evaluate public APIs for agent tools.

The first version answers weather questions through a Python script using DeepSeek, LangChain tool calling, and Open-Meteo. Open-Meteo is the selected initial API provider; its endpoint contracts, usage terms, and limits are recorded below. The public-apis repository is a discovery directory, not an API endpoint.

## 1. Python script entry point

- Use `main.py` as the starter entry point, runnable directly from a Python editor or as a normal Python script.
- Put a sample question in the script so the first run needs no command-line arguments or interactive input.
- Keep the agent callable from Python so another script or a future interface can reuse it.
- Do not introduce a CLI framework, command parser, web server, or interactive command shell.
- Read `DEEPSEEK_API_KEY` from the environment. Support a local `.env` file for development and exclude it from version control.
- Validate required configuration before making model or API calls. Never print the API key.

Use LangChain `create_agent` with `ChatDeepSeek` from `langchain-deepseek`, configured with `model="deepseek-chat"`. Current LangChain integration documentation identifies this model as supporting both tool calling and token-level streaming; `deepseek-reasoner` does not support tool calling. The integration uses `DEEPSEEK_API_KEY`, supports `timeout` and `max_retries`, and exposes the model through LangChain's standard chat-model interface.

Stage 1 selected Python 3.12 and these exact dependency versions, checked against PyPI metadata on 2026-12-16:

| Dependency | Version | Python requirement |
| --- | --- | --- |
| `langchain` | `1.7.0` | `>=3.11` |
| `langchain-deepseek` | `1.2.1` | `>=3.11` |
| `requests` | `2.34.2` | `>=3.10` |
| `python-dotenv` | `1.2.4` | `>=3.10` |
| `pytest` | `9.2.0` | `>=3.10` |
| `tzdata` | `2026.6` | `>=2` |

`tzdata` is included so IANA timezone validation and location-local date handling work on Windows systems that do not provide an operating-system timezone database.

For incremental output, use LangChain's `stream_mode="messages"` with `version="v2"` and render only text content blocks from model messages; tool-call argument chunks are not user-facing text. Use LangChain tool callbacks (`on_tool_start`, `on_tool_end`, and `on_tool_error`) for one progress event per tool invocation, keyed by its run ID. Do not also render tool progress from agent state updates, which would duplicate callback notifications. Live DeepSeek tool-call verification requires an API key and remains pending.

The public API endpoints are `https://geocoding-api.open-meteo.com/v1/search` and `https://api.open-meteo.com/v1/forecast`. Geocoding accepts `name`, optional `count` (1–100), `language`, and `format=json`; successful results are under `results` and include coordinates, country, and IANA timezone. Forecast requests accept coordinates, `daily=temperature_2m_max,temperature_2m_min,precipitation_probability_max,weather_code`, explicit `temperature_unit`, `timezone`, and `start_date`/`end_date`; daily arrays are returned under `daily` with ISO dates, units under `daily_units`. The forecast API supports up to 16 forecast days and 92 past days. Daily aggregations require a timezone. The free API is for non-commercial use under CC-BY 4.0 attribution, with published limits of 10,000 calls/day, 5,000/hour, and 600/minute; this starter must identify Open-Meteo as its data source and must not be used commercially without an appropriate service plan.

References checked for these contracts:

- [LangChain DeepSeek integration](https://docs.langchain.com/oss/python/integrations/chat/deepseek)
- [LangChain agent streaming](https://docs.langchain.com/oss/python/langchain/streaming)
- [DeepSeek tool calls](https://api-docs.deepseek.com/guides/tool_calls)
- [Open-Meteo forecast API](https://open-meteo.com/en/docs)
- [Open-Meteo geocoding API](https://open-meteo.com/en/docs/geocoding-api)
- [Open-Meteo terms of use](https://open-meteo.com/en/terms)
- [PyPI package metadata](https://pypi.org/)

## 2. Shared HTTP requests library

Use the Python `requests` library with one reusable `requests.Session` for public API calls during a run. Use synchronous execution for this starter; it fits a normal Python script and does not require an asynchronous runtime.

All public API HTTP behavior belongs in `http_client.py`:

- Reuse session connections and configure common headers once.
- Accept a configured endpoint and structured query parameters.
- Apply explicit connection and read timeouts.
- Check HTTP status, parse JSON, and handle malformed responses consistently.
- Apply a small, bounded retry policy only for transient failures on safe GET requests. Respect `Retry-After` within a configured wait limit.
- Convert network, HTTP, and parsing failures into consistent errors without exposing secrets or dumping raw responses.
- Close the session when the script exits, including when interrupted.

Keep responsibilities distinct:

| Component | Responsibility |
| --- | --- |
| Shared HTTP client | Sessions, HTTP requests, timeouts, retries, status checks, JSON decoding, transport errors |
| Open-Meteo service | Endpoint selection, provider response validation, and conversion to compact domain data |
| Agent tools | Tool descriptions, typed arguments, input validation, and delegation to the service |
| Agent setup | Model configuration, tool registration, instructions, and execution limits |
| Stream renderer | Display of model text, tool progress, and failures |

Tool functions must not create their own sessions or repeat request, retry, JSON parsing, or transport error handling. DeepSeek communication remains the responsibility of its LangChain integration; the shared client is for the public API tools.

### Initial tools

| Tool | Inputs | Result |
| --- | --- | --- |
| `find_location` | City name and optional country hint | A short list of candidate locations with coordinates, country, and timezone |
| `get_forecast` | Latitude, longitude, and a supported forecast date range | Daily forecast with dates, units, timezone, temperature range, precipitation probability, and weather code |

Use fixed, configured provider endpoints. Do not let the model supply arbitrary URLs. Validate coordinates and date ranges before a request. Return compact structured results rather than entire provider payloads.

Resolve relative dates such as “tomorrow” in the selected location's timezone. If a location is ambiguous, ask for clarification instead of silently selecting an unrelated city. If an API fails, report the failure and avoid inventing forecast data.

## 3. Streaming responses

Consume LangChain's agent streaming interface so the script can display model text as it arrives and show tool execution progress. Use the verified `messages` stream mode with `version="v2"` for text and tool callbacks for progress.

Expected flow:

1. The script provides a question and starts an agent run.
2. DeepSeek streams a response or tool-call argument fragments.
3. LangChain assembles a complete tool call and executes its registered tool.
4. The renderer shows tool-start and tool-finish progress once per invocation.
5. The completed API result returns to the model.
6. DeepSeek streams the user-facing answer, which the renderer prints immediately with output flushing.
7. The run ends and resources are closed.

The renderer must distinguish text, tool-call fragments, tool results, and internal events. Do not execute partial tool-call arguments or print raw event objects. Use the framework's tool execution rather than writing a second dispatch loop.

Public API responses will be normal JSON responses. Streaming refers to model output and agent progress; it does not imply that forecast data arrives token by token.

Avoid printing the same answer twice when both token events and completed state updates contain it. Keep progress messages visually separate from answer text, and do not display hidden reasoning. Apply a bounded agent execution limit so repeated tool calls cannot run indefinitely. On interruption or a streaming failure, stop cleanly and mark any partially displayed answer as incomplete.

## Project structure

The project includes this plan, the [detailed implementation checklist](todo.md), and the application files below.

```text
agent-tool-calling/
|-- README.md                         # Overview and setup instructions
|-- docs/
|   |-- implementation-plan.md        # This plan
|   `-- todo.md                       # Detailed stages and completion criteria
|-- main.py                           # Sample question and script entry point
|-- requirements.txt                  # Dependencies pinned after compatibility checks
|-- .env.example                      # Placeholder configuration, no real secrets
|-- .gitignore                        # Excludes .env, virtual environments, caches
|-- agent_app/
|   |-- __init__.py
|   |-- config.py                     # Environment loading and configuration checks
|   |-- agent.py                      # DeepSeek model and LangChain agent setup
|   |-- streaming.py                  # Stream event handling and output rendering
|   |-- clients/
|   |   |-- __init__.py
|   |   `-- http.py                   # Shared requests.Session and HTTP behavior
|   |-- services/
|   |   |-- __init__.py
|   |   `-- weather.py                # Open-Meteo endpoints and normalized results
|   `-- tools/
|       |-- __init__.py
|       `-- weather.py                # Typed tool definitions and delegation
`-- tests/
    |-- test_http_client.py           # HTTP failures, timeout and retry behavior
    |-- test_weather_tools.py         # Validation and provider result handling
    |-- test_streaming.py             # Event ordering and duplicate-output prevention
    |-- test_agent.py                 # Offline agent construction
    |-- test_config.py                # Configuration and secret handling
    `-- test_main.py                  # Entry-point error handling
```

### Dependencies

| Dependency | Purpose |
| --- | --- |
| `langchain` | Agent orchestration and tool interfaces |
| `langchain-deepseek` | DeepSeek chat model integration |
| `requests` | Shared public API HTTP client |
| `python-dotenv` | Optional development environment loading |
| `pytest` | Focused implementation tests |
| `tzdata` | IANA timezone data on Windows |

Exact versions are pinned in `requirements.txt`; selected versions and supported Python requirements are recorded in Stage 1 above.

## Implementation sequence

1. Validate DeepSeek streaming/tool support and Open-Meteo endpoint contracts; select compatible dependency versions.
2. Add configuration and the shared HTTP client with bounded network behavior.
3. Add the weather service and register the two typed tools.
4. Configure the agent and implement streaming event rendering.
5. Wire the sample question through `main.py` and document setup and expected output.
6. Run focused mocked tests, then a real end-to-end check when a DeepSeek API key is available.

## Acceptance criteria

- A normal Python script run answers the sample question without CLI arguments or interactive input.
- Both tools use the same shared HTTP client; transport logic is not duplicated.
- The run visibly shows tool progress and streams answer text before the final response completes.
- The answer uses returned API values with explicit dates and units.
- Invalid inputs, missing locations, HTTP failures, and interrupted streams produce clear outcomes without fabricated data or secret disclosure.
- Agent execution and network retries are bounded, and sessions close on success, error, or interruption.
- Focused tests cover timeout/retry behavior, malformed provider responses, location ambiguity, and streaming output duplication.
- A real run verifies that the selected DeepSeek model can stream a tool call, receive its result, and stream a grounded final answer. If credentials are unavailable, report that verification as pending.

## Deferred work

Additional API providers, conversation persistence, a web interface, asynchronous requests, and parallel tool execution can follow after this starter works. They are outside the first implementation.
