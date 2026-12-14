# Proposed project structure

Only this document, `plan.md`, `todo.md`, and empty directories are created now. Entries marked **planned** below are future files, not existing implementation.

```text
observability-langsmith/
├── docs/
│   ├── plan.md
│   ├── project-structure.md
│   └── todo.md
├── src/
│   └── support_assistant/
│       ├── config/
│       ├── providers/
│       ├── observability/
│       ├── retrieval/
│       ├── workflows/
│       ├── tools/
│       └── evaluation/
├── scripts/
├── data/
│   ├── knowledge/
│   ├── fixtures/
│   └── evaluation/
├── artifacts/
│   ├── index/
│   └── experiments/
├── tests/
│   ├── unit/
│   └── integration/
├── main.py                  [planned]
├── pyproject.toml           [planned]
├── uv.lock                  [planned]
├── .python-version          [planned]
├── .env.example             [planned]
├── .gitignore               [planned]
└── README.md                [planned]
```

## Responsibilities

| Location | Intended contents |
| --- | --- |
| `main.py` | Thin Python entry point: read invocation inputs, load configuration, invoke the workflow, print the answer, and finish trace delivery. |
| `src/support_assistant/config/` | Environment configuration, validation, and environment-to-project selection. |
| `src/support_assistant/providers/` | DeepSeek generation client and Bailian embedding client. |
| `src/support_assistant/observability/` | LangSmith setup, request context, metadata, redaction, and trace delivery. |
| `src/support_assistant/retrieval/` | Document loading, chunking, embeddings, local index persistence, and search. |
| `src/support_assistant/workflows/` | Support question flow, prompt versions, conversation context, and later tool orchestration. |
| `src/support_assistant/tools/` | Simulated subscription lookup and ticket creation using synthetic data. |
| `src/support_assistant/evaluation/` | Dataset handling, evaluators, experiment execution, and feedback helpers. |
| `scripts/` | Future Python entry scripts for ingestion and evaluations. |
| `data/knowledge/` | Versioned synthetic product documentation and support policies. |
| `data/fixtures/` | Synthetic customer accounts, subscriptions, and tool responses. |
| `data/evaluation/` | Curated questions, expected facts, source references, and dataset versions. |
| `artifacts/index/` | Generated local embedding index and its configuration/version metadata. |
| `artifacts/experiments/` | Generated local experiment exports and summaries. LangSmith remains the source for recorded experiments. |
| `tests/unit/` | Focused deterministic checks for application behavior. |
| `tests/integration/` | Explicit checks against provider APIs and LangSmith, using configured credentials. |

## Future setup decisions

- Configure uv to install the application package from `src` so the root script can import it consistently.
- Document script invocation through uv after the project manifest exists.
- Introduce dependencies only when a milestone needs them. Expected initial libraries are the OpenAI-compatible client SDK, LangSmith SDK, and configuration loading support; retrieval may add a small numerical dependency.
- Ignore `.env`, generated indexes, local experiment exports, caches, and virtual environments before introducing secrets or generated files.
- Commit synthetic source data and curated evaluation cases; do not commit real customer data.
- Add package initialization files and concrete Python modules only during implementation.
- Empty directories are currently local scaffolding. Git does not retain empty directories; tracked files will be added when implementation begins.

See [plan.md](plan.md) for the milestone sequence and observability contract, and [todo.md](todo.md) for the detailed execution checklist.
