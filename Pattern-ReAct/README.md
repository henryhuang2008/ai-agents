# ReAct Support

A Python customer support demo using text-based ReAct, DeepSeek chat, local keyword retrieval over return policies, and simulated replacements backed by SQLite. OpenAI chat is an optional alternative.

Policy retrieval reads the Markdown source files directly. It filters by the customer's order, region, category, and dates, then ranks passages by keyword overlap and returns source citations. It uses no vector database, embedding model, embedding API key, or indexing step. Keyword search is intentionally simple and can miss synonyms or paraphrases, so the LLM must treat the passages as evidence and ask when the evidence is incomplete.

## Setup

Use Python 3.12 and `uv` to install the locked environment:

```powershell
uv sync --locked --cache-dir .local/uv-cache
```

Optionally install OpenAI chat support:

```powershell
uv sync --locked --extra openai --cache-dir .local/uv-cache
```

These commands manage dependencies. The application itself has no CLI: use the Python files with VS Code or another IDE's Run/Debug action.

## Configure

Copy `.env.example` to `.env` if needed. Keep API keys local. DeepSeek is the default and requires `DEEPSEEK_API_KEY`; `DEEPSEEK_MODEL` defaults to `deepseek-flash` and `DEEPSEEK_BASE_URL` defaults to `https://api.deepseek.com`. To use OpenAI, set `LLM_PROVIDER=openai` and configure its key and model. OpenAI requires the optional dependency extra.

No embedding settings or Bailian key are needed. Older `DASHSCOPE_*`, `EMBEDDING_*`, and `CHROMA_*` entries in an existing `.env` are ignored by the current application and can be removed manually.

## Run from an IDE

1. Select the project's `.venv` Python interpreter.
2. Open `run.py` and run it as a normal Python file.
3. Edit `CUSTOMER_ID` and `CUSTOMER_MESSAGES` in `run.py` to try other requests. The example stops at a proposed replacement; it does not confirm it automatically.
4. To evaluate behavior, run `evaluate.py`. It defaults to offline scripted evaluation and does not need API keys or network access.

`ingest_policies.py` is no longer needed. Policy files are loaded directly at runtime; there is no index to build or refresh.

## How the agent works

The custom `ReActRunner` implements text-based ReAct: it reads a model response such as `Action: get_order`, parses it, runs an allowed tool, and sends the result back as an observation. The model continues until it returns `Final Answer:` or reaches a safety limit. LangChain supplies chat model and message integrations; this project does not use a LangChain agent factory or LangGraph.

The read-only tools look up orders, retrieve policy passages, check stock, and estimate delivery. The model can prepare a replacement proposal, but only a trusted customer confirmation route can commit a simulated replacement. Business rules and transaction safety are enforced in application code, not by the prompt.

## Policy sources and retrieval

Policy Markdown files live in `data/policies/`. Each file has JSON front matter for policy ID, version, region, product category, effective dates, overrides, and related sections. Policy text uses level-two headings. Changing a source file takes effect on the next retrieval; no rebuild is required.

`get_return_policy` first resolves the order and item through the authenticated customer context. The retriever selects policies using trusted order facts and the configured business clock, then ranks eligible chunks by normalized keyword overlap with the product, category, and question. It includes required linked sections within the configured evidence budget and preserves exact source text and citation metadata. It does not infer eligibility from a numeric search score; the agent must explain claims from citations and clarify if the evidence is insufficient.

The scoring is a lightweight lexical baseline, not semantic search. If the policy corpus grows or paraphrase-heavy questions become important, a search service can be added behind the retriever interface later.

## Python API

```python
from react_support.app import create_app

application = create_app()
session = application.create_session(customer_id="CUST-001")
response = session.handle_message("Where is order ORD-1001?")
print(response.answer)
```

`create_app()` validates local policy documents and the selected chat provider before initializing simulated state. It makes no chat request during construction. Policy retrieval is local and makes no embedding or indexing requests. The app and scripts do not perform work on import.

## Evaluation and boundaries

`evaluate.py` runs 22 synthetic scenarios with a scripted model by default. It uses the same local keyword retriever and real application/SQLite code, but it does not measure live model quality. Policy-answer cases require a separate evidence review before they count as semantically supported. Live evaluation requires explicit case selection; simulated writes are disabled by default.

The project does not call real commerce, payment, refund, or shipping systems. Customer/order fixtures are synthetic. Replacements are simulated and require explicit confirmation.

See [docs/PROJECT_PLAN.md](docs/PROJECT_PLAN.md) for the architecture and [docs/todo.md](docs/todo.md) for implementation history and decisions.
