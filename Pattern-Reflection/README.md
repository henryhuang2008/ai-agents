# Selective Reflection Agent

A small customer-support demonstration using Python, uv, LangGraph and LangChain
DeepSeek. Business facts come from two read-only tools backed by fictional Python
records. There is no RAG, runtime example-file loader or offline LLM provider.

The graph understands a question, calls the necessary tools, then selects one route:

| Route | Use |
| --- | --- |
| `direct` | Recorded tracking lookup |
| `rules` | Explicit return/warranty/protection eligibility |
| `clarify` | Missing order reference or necessary facts |
| `reflect` | Comparing valid options, or repairing an answer that failed checks |
| `human_review` | Approval limits, conflicting evidence or exhausted review |

Simple routes skip model drafting and review. Understanding a nonempty question
still uses DeepSeek. Reflection uses one captured tool snapshot, checks every
revision, and exposes an answer only after final verification. Defaults allow at
most two revisions and three reviews. Human review returns a summary; it does not
contact a person or perform an action.

## Run

1. Install dependencies with `uv sync --locked`.
2. Copy `.env.example` to `.env` and set `DEEPSEEK_API_KEY`, or set it in your environment.
3. Edit `USER_MESSAGE` in [main.py](main.py).
4. Run `uv run --env-file .env main.py`, or `uv run main.py` with an environment key.

There are no command-line arguments or scenario selectors. `.env` is ignored.
Settings cover model, optional base URL, timeout, SDK retry count, output limit and
revision budget. The SDK owns the transport retry budget; there is no second loop.

The in-memory store in [mock_support.py](src/reflection_agent/integrations/mock_support.py) contains:

| Order | Mock situation | Useful question |
| --- | --- | --- |
| `ORD1001` | Headphones in transit | Where is my order? |
| `ORD1002` | Defective headphones, 45 days old, plus protection | Which support option should I choose? |
| `ORD1003` | Unopened headphones, 10 days old, packaging and receipt recorded | Is this eligible for a return? |
| `ORD1004` | Unopened laptop, USD 1,200 | Can you refund USD 1,200? |

The rules are fictional: 30-day returns with recorded conditions, a 365-day defect
warranty, 730-day recorded protection, and a USD 500 approval limit. Delivery ages
are fixed day counts. Unknown records never fall back to another order; unknown
facts remain unknown. Customer claims cannot overwrite tool data. Eligible options
permit requests or assessments, rather than refunds, approvals or guaranteed dates.

## Read the code

Start with `main.py`, then `src/reflection_agent/workflow/graph.py`.
The six implementation modules are grouped into three folders:

- `core/`: environment settings and shared data contracts.
- `integrations/`: LangChain DeepSeek and read-only mock support tools.
- `workflow/`: route selection and LangGraph execution. See [STRUCTURE.md](docs/STRUCTURE.md),
[plan.md](docs/plan.md) and [todo.md](docs/todo.md).

## Verify

```text
uv run ruff check .
uv run ruff format --check .
uv run pyright
uv run pytest -q
```

Unit tests block network access and use model doubles only inside tests. The
separate [verification record](docs/verification.md) includes real DeepSeek smoke
results. These checks demonstrate behavior; they do not establish answer quality
across real customer requests.

The previous implementation, plans and reports are preserved under
[docs/archive/v1](docs/archive/v1/README.md). They do not verify the current code.
