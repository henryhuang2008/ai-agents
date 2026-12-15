# Implementation TODO

Detailed stages for the [Python agent implementation plan](implementation-plan.md).

API discovery reference: [public-apis/public-apis](https://github.com/public-apis/public-apis).

## Current status

- [x] Document the Python script entry point, shared HTTP client, and streaming requirements.
- [x] Document the proposed project structure and acceptance criteria.
- [x] Break implementation into the stages below.
- [ ] Implement the application. No application code or dependencies have been added yet.

All unchecked items describe future work. Complete stages in order, and mark a stage complete only when its completion criteria have been verified. If a check needs unavailable credentials, leave it unchecked and record the reason.

## Stage 1: Confirm integrations and dependency versions

Goal: establish the API and framework contracts before implementing against them.

- [ ] Select a supported Python version.
- [ ] Check compatible versions of `langchain`, `langchain-deepseek`, `requests`, `python-dotenv`, and `pytest`.
- [ ] Confirm the selected DeepSeek model supports tool calling and streaming together.
- [ ] Verify `ChatDeepSeek` configuration and LangChain `create_agent` integration for those versions.
- [ ] Verify supported streaming modes and event shapes for model text, tool calls, tool starts, tool results, and failures.
- [ ] Determine whether tool-start progress requires callbacks in addition to stream events; avoid duplicate progress notifications.
- [ ] Check Open-Meteo geocoding and forecast endpoints, query parameters, response fields, date limits, usage terms, and rate limits.
- [ ] Record the selected model, dependency versions, endpoints, and any provider restrictions in the implementation plan.

Completion: integration contracts are documented, with live credential-dependent checks identified separately if they cannot yet run.

## Stage 2: Prepare project files and configuration

Depends on: Stage 1.

Planned files: `requirements.txt`, `.env.example`, `.gitignore`, `agent_app/__init__.py`, and `agent_app/config.py`.

- [ ] Create the package structure from the implementation plan.
- [ ] Pin the compatible dependency versions selected in Stage 1.
- [ ] Load `DEEPSEEK_API_KEY` from the environment and optionally load local development settings from `.env`.
- [ ] Define model selection, HTTP timeouts, retry limits, and agent execution limits in one configuration module.
- [ ] Provide placeholder configuration in `.env.example` without real credentials.
- [ ] Exclude `.env`, virtual environments, and generated caches from version control.
- [ ] Validate required configuration before starting a run, with an actionable missing-key message.

Completion: configuration loads consistently, missing credentials fail clearly, and secrets are excluded from files and output.

## Stage 3: Implement the shared HTTP client

Depends on: Stage 2.

Planned file: `agent_app/http_client.py`.

- [ ] Create one reusable `requests.Session` for the public API tools during each script run.
- [ ] Provide a shared JSON GET operation that accepts configured endpoints and query parameters.
- [ ] Set common headers and explicit connection and read timeouts centrally.
- [ ] Centralize HTTP status checking and JSON decoding.
- [ ] Distinguish connection failures, timeouts, rate limits, HTTP errors, and invalid JSON through consistent error handling.
- [ ] Add bounded retries for transient failures on safe GET requests; do not retry ordinary input errors.
- [ ] Respect `Retry-After` within the configured wait limit and avoid stacking multiple retry mechanisms.
- [ ] Close the session reliably on success, failure, and interruption.
- [ ] Keep provider field validation in the service layer and DeepSeek transport in its LangChain integration.

Completion: all public API transport behavior has one implementation that both tools can reuse.

## Stage 4: Implement the weather service and typed tools

Depends on: Stage 3.

Planned files: `agent_app/weather_service.py` and `agent_app/tools.py`.

- [ ] Implement location lookup using the configured Open-Meteo geocoding endpoint.
- [ ] Normalize location results to a short candidate list containing coordinates, country, and timezone.
- [ ] Implement daily forecast retrieval with explicit dates, units, and timezone.
- [ ] Normalize temperature ranges, precipitation probabilities, and weather codes into compact results.
- [ ] Handle empty location results, missing provider fields, and unavailable forecast values explicitly.
- [ ] Define `find_location` and `get_forecast` with typed arguments and useful tool descriptions.
- [ ] Validate coordinates, supported date ranges, and required inputs before making requests.
- [ ] Preserve multiple plausible location candidates so the agent can ask for clarification.
- [ ] Resolve relative dates using the selected location's timezone and a reliable current-date source.
- [ ] Convert expected service failures into useful tool results without fabricated weather data.
- [ ] Confirm both tools receive the same shared client through the service and contain no duplicated HTTP logic.

Completion: both tools return structured domain data and handle invalid or incomplete data consistently.

## Stage 5: Configure the DeepSeek agent

Depends on: Stages 1 and 4.

Planned file: `agent_app/agent.py`.

- [ ] Configure `ChatDeepSeek` with the selected model and environment-provided credentials.
- [ ] Register both tools with LangChain `create_agent`.
- [ ] Instruct the agent to use API results for current forecasts and include dates and units in answers.
- [ ] Instruct it to clarify ambiguous locations and explain unavailable data or API failures.
- [ ] Provide reliable date context for relative-date questions.
- [ ] Set bounded model network behavior and an agent execution limit using supported configuration.
- [ ] Keep tool dispatch in LangChain rather than creating a second manual dispatch loop.
- [ ] Expose reusable agent construction and execution interfaces for the script entry point.

Completion: the agent can select and chain the registered tools with bounded execution and clear failure behavior.

## Stage 6: Implement streaming output

Depends on: Stages 1 and 5.

Planned file: `agent_app/streaming.py`.

- [ ] Consume the verified LangChain model-message and agent-progress event interfaces.
- [ ] Print user-facing model text incrementally and flush output as chunks arrive.
- [ ] Show tool-start, tool-success, and tool-failure progress once per invocation, tracking invocation identifiers.
- [ ] Distinguish tool-call argument fragments from printable answer text.
- [ ] Let LangChain assemble and execute complete tool calls.
- [ ] Keep tool progress separate from answer text and omit raw event objects and hidden reasoning.
- [ ] Prevent duplicate answer text when both token streams and completed updates contain it.
- [ ] Handle streams containing tool calls without an initial text response.
- [ ] On interruption or failure, mark any partial answer as incomplete and allow cleanup to finish.

Completion: text appears before response completion, tool progress is visible, and output contains no duplicated answer or partial tool JSON.

## Stage 7: Wire the Python script entry point

Depends on: Stages 2 through 6.

Planned file: `main.py`.

- [ ] Add an editable sample question, such as “Will I need an umbrella in Shanghai tomorrow?”
- [ ] Load configuration, create the shared client and service, build the agent, and consume its stream.
- [ ] Make the script runnable directly from a Python editor or as a normal Python script.
- [ ] Do not add command-line arguments, a CLI framework, an interactive input loop, or a web server.
- [ ] Handle missing configuration, provider failures, execution limits, and interruption with clear output.
- [ ] Ensure resources are closed on every exit path.

Completion: one script run carries the sample question through tool calls to a streamed answer without requiring interactive input. A clarification response ends the run; the user can edit the sample question and rerun it.

## Stage 8: Verify behavior and finish documentation

Depends on: Stage 7.

Planned files: `tests/test_http_client.py`, `tests/test_weather_tools.py`, `tests/test_streaming.py`, and updates to `README.md` and the implementation plan.

- [ ] Test HTTP timeouts, bounded retries, rate-limit handling, invalid JSON, and session cleanup with mocked responses.
- [ ] Test empty and ambiguous location results, invalid coordinates, unsupported dates, missing forecast fields, and timezone-sensitive date resolution.
- [ ] Test mixed streaming events, tool-only initial responses, repeated state updates, multiple tool invocations, and interrupted output with deterministic fixtures.
- [ ] Run the focused tests without requiring a real API key or live network access.
- [ ] When credentials are available, verify a real DeepSeek run that streams a tool call, receives its result, and streams the final answer.
- [ ] Compare the real answer's dates, units, and weather values with the actual tool results.
- [ ] Confirm visible incremental text output and tool progress during the real run.
- [ ] Confirm both public API tools share one client and no transport logic is duplicated.
- [ ] Update the README with setup, environment variables, script usage, expected output, and known limitations.
- [ ] Update the plan and this checklist to match the delivered structure and verified behavior.
- [ ] Record any credential-dependent verification still pending; do not mark it passed based only on mocks.

Completion: focused checks pass, the documented script workflow matches actual behavior, and real integration verification is either completed or explicitly recorded as pending.

## Outside the first version

Additional API providers, a web interface, conversation persistence, asynchronous requests, and parallel tool execution remain deferred as described in the implementation plan.
