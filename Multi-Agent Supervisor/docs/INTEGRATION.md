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
| Verified model alias | `deepseek-chat` |
| Provider checks | Passed on 2026-12-17: basic response, tool round trip, standalone structured output |
| Supervisor case | Passed live through `main.py` on 2026-12-17: three subagents, eight model calls, `needs_information` |

Run `uv run python main.py` with `DEEPSEEK_API_KEY` configured to investigate the
synthetic retail case through the supervisor. Standalone integration checks run
only through `scripts/live_smoke.py`. Both commands make live requests; default
tests use deterministic models and mocked startup calls without provider requests.

The verified sequence was a basic response, a LangChain agent calling
`add_numbers(19, 23)` and receiving `42`, a model response following that tool
result, and a separate structured-output request yielding status `ok` and value
`7`. These checks use `ChatDeepSeek` from `langchain-deepseek`.

The case agents additionally use LangChain `ToolStrategy` with `SpecialistResult`
and `ResolutionProposal` schemas alongside their business/delegation tools. The
live reference run called the support, logistics, and payments subagents and
returned all structured results in eight model calls.

Support requested missing delivery information, while logistics and payments
completed their scoped checks. The application returned `needs_information`
with no action, including when the model proposed a remedy before all specialist
work was complete. The synthetic inventory ETA is explicitly defined as arrival
at the customer's destination. No refund or replacement was executed.

Offline coverage includes the complete three-agent path, evidence provenance,
unauthorized access before model execution, shared budgets, expired deadlines,
single structured-output repair, repeated delegation caching, incomplete
specialists, and policy rejection of impossible deadlines. All 28 tests passed.

This validates one reference investigation. Persistent Human-in-the-Loop approval,
checkpoint recovery, action execution integration, and the full evaluation suite
remain future stages. Retrieved evidence references are validated; this does not
guarantee the factual grounding of every free-text model statement.
