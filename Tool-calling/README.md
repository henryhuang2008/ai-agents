# DeepSeek tool-calling agent

A Python script that uses LangChain, DeepSeek, and Open-Meteo to answer weather questions.

The starter will run from `main.py`, share HTTP request handling across tools through the `requests` library, and stream model responses and tool progress. It will have no CLI framework, command-line arguments, or interactive command shell.

See [the implementation plan and project structure](docs/implementation-plan.md).

Track the work in the [detailed implementation stages](docs/todo.md).

## Setup

Requires Python 3.12 and [uv](https://docs.astral.sh/uv/).

```powershell
uv venv --python 3.12 .venv
uv pip install --python .venv\Scripts\python.exe -r requirements.txt
Copy-Item .env.example .env
```

Set `DEEPSEEK_API_KEY` in `.env`, then run the sample question:

```powershell
uv run --python .venv\Scripts\python.exe main.py
```

Edit `SAMPLE_QUESTION` in `main.py` to ask a different question. The script runs
once and does not prompt for input. Its progress messages are separate from
streamed answer text. API key, timeouts, retry limits, model, and agent recursion
limit can be configured in `.env`.

Example output (the streamed answer contains live API values):

```text
[Tool] Searching for the location...
[Tool] Done.
[Tool] Fetching the forecast...
[Tool] Done.
Tomorrow in Shanghai, China: [answer based on the returned forecast]
```

Open-Meteo's free API is for non-commercial use under CC-BY 4.0; this app
attributes forecast data to Open-Meteo. Its published free-service limits are
10,000 calls/day, 5,000/hour, and 600/minute. Use an appropriate plan for
commercial applications.

The script handles one question per run. If a location is ambiguous, it asks
for clarification; edit the sample question and rerun it. Forecast dates are
limited to 92 days in the past through 16 days ahead, with up to 16 dates per
request.

The focused tests use mock responses and do not require credentials or live
API calls. Implementation and mocked verification are complete; the real
DeepSeek integration remains pending. See [the implementation
plan](docs/implementation-plan.md) and [the implementation stages](docs/todo.md)
for integration details and verification status.
