# Project structure

Implemented and organized by responsibility on 2026-12-13. Generated environments, caches and bytecode are omitted.

```text
Pattern-Reflection/
  .env.example
  .gitignore
  .python-version
  pyproject.toml
  uv.lock
  README.md
  main.py
  src/reflection_agent/
    __init__.py
    core/
      __init__.py
      config.py
      schemas.py
    integrations/
      __init__.py
      deepseek.py
      mock_support.py
    workflow/
      __init__.py
      router.py
      graph.py
  tests/
    conftest.py
    test_tools.py
    test_router.py
    test_llm.py
    test_graph.py
  docs/
    plan.md
    todo.md
    STRUCTURE.md
    verification.md
    live-smoke.json
    archive/v1/
      README.md
      plan.md
      todo.md
      previous-implementation.zip
      reports/
        evaluation.json
        evaluation.md
        live-smoke.json
        verification.md
```

| File | Responsibility |
| --- | --- |
| `main.py` | Editable `USER_MESSAGE`; run graph and print the result |
| `core/config.py` | Validated environment settings and masked credentials |
| `core/schemas.py` | Customer claims, tool facts, draft, review, decision and result |
| `integrations/mock_support.py` | Two read-only LangChain tools, in-memory orders and explicit business rules |
| `workflow/router.py` | Five route choices, canonical simple answers and structural draft checks |
| `integrations/deepseek.py` | Lazy `ChatDeepSeek`, four operation prompts and strict JSON validation |
| `workflow/graph.py` | LangGraph nodes, immutable serialized tool snapshot and bounded reflection |
| `tests/conftest.py` | Block unit-test network access and real credentials |
| `tests/test_*.py` | Tool boundaries, routing, model JSON boundary and workflow checks |
| `docs/live-smoke.json` | Sanitized current live integration results; never runtime input |
| `docs/archive/v1/` | Earlier design and verification, retained only as history |

No active RAG package, example dataset directory, evaluation driver, hosted service,
argument parser or CLI entry point remains. `.env` is optional and ignored.

The shared parent `AGENTS.md` supplies workspace instructions. User requirements
select LangChain DeepSeek and no embeddings for this project.
