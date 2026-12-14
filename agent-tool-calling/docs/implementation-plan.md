# Python agent implementation plan

## Scope and status

This document defines the implementation to build next. Only documentation is being created at this stage; the application files and directories listed below are proposed, not implemented.

User-shared API directory: [public-apis/public-apis on GitHub](https://github.com/public-apis/public-apis). Use this reference to discover and evaluate public APIs for agent tools.

The first version will answer weather questions through a Python script using DeepSeek, LangChain tool calling, and Open-Meteo. Open-Meteo is the proposed initial API provider; the public-apis repository is a discovery directory, not an API endpoint. Confirm the provider's current endpoint contracts, usage terms, and limits before implementation.

## 1. Python script entry point

- Use `main.py` as the starter entry point, runnable directly from a Python editor or as a normal Python script.
- Put a sample question in the script so the first run needs no command-line arguments or interactive input.
- Keep the agent callable from Python so another script or a future interface can reuse it.
- Do not introduce a CLI framework, command parser, web server, or interactive command shell.
- Read `DEEPSEEK_API_KEY` from the environment. Support a local `.env` file for development and exclude it from version control.
- Validate required configuration before making model or API calls. Never print the API key.

Proposed model integration: LangChain `create_agent` with `ChatDeepSeek` from `langchain-deepseek`, using a DeepSeek model that supports tool calling. Validate the selected model's tool-calling and streaming support during implementation.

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

Consume LangChain's agent streaming interface so the script can display model text as it arrives and show tool execution progress. Use supported message and agent-update stream modes, verifying their event shapes against the dependency versions selected during implementation.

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

## Proposed project structure

The planning deliverables are `README.md`, this plan, and the [detailed implementation checklist](todo.md). All other files below are intended for the implementation stage.

```text
agent-tool-calling/
|-- README.md                         # Overview and, later, setup instructions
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
|   |-- http_client.py                # Shared requests.Session and HTTP behavior
|   |-- weather_service.py            # Open-Meteo endpoints and normalized results
|   |-- tools.py                      # Typed tool definitions and delegation
|   |-- agent.py                      # DeepSeek model and LangChain agent setup
|   `-- streaming.py                  # Stream event handling and output rendering
`-- tests/
    |-- test_http_client.py           # HTTP failures, timeout and retry behavior
    |-- test_weather_tools.py         # Validation and provider result handling
    `-- test_streaming.py             # Event ordering and duplicate-output prevention
```

### Planned dependencies

| Dependency | Purpose |
| --- | --- |
| `langchain` | Agent orchestration and tool interfaces |
| `langchain-deepseek` | DeepSeek chat model integration |
| `requests` | Shared public API HTTP client |
| `python-dotenv` | Optional development environment loading |
| `pytest` | Focused implementation tests |

Select and pin compatible versions during implementation. No dependency installation is part of this documentation stage.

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
