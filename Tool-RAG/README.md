# Tool RAG for retail support

This project explores how a retail support assistant retrieves a shortlist of tools before asking DeepSeek to call them. The example follows a customer checking whether a return was received and when their refund will arrive.

Start with the [design and evaluation plan](docs/tool-rag-design.md), then follow the [implementation checklist](docs/todo.md).

| Path | Purpose |
| --- | --- |
| `main.py` | Planned starter script that runs the sample support question |
| `docs/` | Architecture, worked example, and evaluation plan |
| `src/tool_rag/catalog/` | Tool contracts and synthetic fixture lookups |
| `src/tool_rag/config/` | DeepSeek model configuration |
| `src/tool_rag/retrieval/` | BM25 tool retrieval |
| `src/tool_rag/workflow/` | LangGraph state and routing |
| `data/fixtures/` | Planned synthetic order, shipping, and return records |
| `evals/cases/` | Planned evaluation questions and expected tool calls |
| `tests/` | Planned tests for retrieval, execution, and answer grounding |

The repository currently contains the design and directory scaffold. ## Run the demo

Requires Python 3.11 or 3.12.

```powershell
uv sync
$env:DEEPSEEK_API_KEY = "your-key"
$env:DEEPSEEK_MODEL = "deepseek-chat"  # optional
uv run python main.py
```

Edit `QUESTION` in `main.py` to try another scenario. The demo prints the answer, retrieved tool names, and executed tool names.

Run local fixture and retrieval tests with:

```powershell
uv run pytest
```
