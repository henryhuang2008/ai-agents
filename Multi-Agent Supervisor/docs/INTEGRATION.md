# DeepSeek Integration Evidence

The application model interface is LangChain's `ChatDeepSeek` from
`langchain-deepseek`. Application code does not invoke a provider SDK directly.
The locked dependency set is recorded in `uv.lock`.

| Item | Current value |
| --- | --- |
| Python requirement | `>=3.12` |
| LangChain | `1.7.0` |
| `langchain-deepseek` | `1.2.1` |
| LangGraph | `1.3.3` |
| SQLite checkpoint integration | `langgraph-checkpoint-sqlite 3.2.0` |
| Candidate model alias | `deepseek-chat` |
| Provider checks | Not yet run; require explicit local credentials and a live request |

`deepseek-chat` is only a candidate alias. Run `uv run python scripts/live_smoke.py`
with `DEEPSEEK_API_KEY` set to check a basic response, a LangChain tool round trip,
and structured output. Do not treat dependency installation or model construction
as evidence that provider capabilities work. Record actual results here only after
the live checks complete; live checks are intentionally excluded from default tests.
