# Project structure

Current simplified implementation. Package folders contain `__init__.py`.
Ignored environments, caches, build files, and `artifacts/` are omitted.

```text
Pattern-Classification-Routing/
├── main.py
├── README.md
├── pyproject.toml
├── uv.lock
├── .python-version
├── .env.example
├── .gitignore
├── src/routing_classification/
│   ├── __init__.py
│   ├── classification.py
│   ├── router.py
│   ├── workflow.py
│   ├── core/
│   │   ├── __init__.py
│   │   ├── config.py
│   │   ├── contracts.py
│   │   ├── errors.py
│   │   └── schemas.py
│   ├── integrations/
│   │   ├── __init__.py
│   │   └── llm.py
│   ├── agents/
│   │   ├── __init__.py
│   │   ├── base.py
│   │   ├── order.py
│   │   ├── product.py
│   │   └── support.py
│   └── tools/
│       ├── __init__.py
│       ├── mock_data.py
│       ├── orders.py
│       ├── products.py
│       └── support.py
├── scripts/
│   └── smoke.py
├── tests/
│   ├── __init__.py
│   ├── conftest.py
│   ├── fakes.py
│   ├── test_classification.py
│   ├── test_router.py
│   ├── test_tools.py
│   ├── test_agents.py
│   ├── test_workflow.py
│   ├── test_llm.py
│   └── test_main.py
└── docs/
    ├── plan.md
    ├── todo.md
    ├── architecture.md
    ├── configuration.md
    ├── STRUCTURE.md
    ├── verification.md
    └── live-smoke.json
```

`classification.py` owns extraction/safety instructions and strict JSON parsing. `workflow.py`
checks outcomes and runs tasks; `router.py` contains all explicit agent-selection conditions.
Each agent has its own prompt/tool, and `agents/base.py` contains the bounded tool loop.
`tools/mock_data.py` is the sole source of business facts. `integrations/llm.py` exposes
`LLMClient` and an isolated default-provider factory; `core` defines configuration, contracts, schemas, and controlled errors.

The former implementation, old documentation, and historical evaluation artifacts are saved in
ignored `artifacts/before-simplification/`; they are not active application modules or evidence
for this new flow.

