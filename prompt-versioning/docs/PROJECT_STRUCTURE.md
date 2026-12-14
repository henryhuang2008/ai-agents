# Proposed project structure

This tree describes a future implementation. The current project contains planning documentation only: `docs/PLAN.md`, `docs/PROJECT_STRUCTURE.md`, and `docs/todo.md`.

```text
prompt-versioning/
├── docs/
│   ├── PLAN.md
│   ├── PROJECT_STRUCTURE.md
│   └── todo.md
├── main.py
├── pyproject.toml
├── uv.lock
├── .env.example
├── .gitignore
├── README.md
├── ticket_assistant/
│   ├── __init__.py
│   ├── models.py
│   ├── prompt_store.py
│   ├── rendering.py
│   └── service.py
├── prompts/                    # Local prompt data; excluded from Git
│   ├── active.yaml
│   ├── category/
│   │   ├── v001.yaml
│   │   └── v002.yaml
│   ├── priority/
│   │   └── v001.yaml
│   └── suggested_reply/
│       ├── v001.yaml
│       ├── v002.yaml
│       └── v003.yaml
├── examples/
│   └── ticket.txt
└── tests/
    ├── test_prompt_store.py
    ├── test_rendering.py
    ├── test_service.py
    └── test_main.py
```

## File responsibilities

| Path | Responsibility |
| --- | --- |
| `main.py` | Parse ticket input, load configuration, call the service, and output results or errors. |
| `pyproject.toml` | Declare Python compatibility, runtime dependencies, and development dependencies managed by uv. |
| `uv.lock` | Record resolved dependency versions; generate with uv during implementation. |
| `.env.example` | Document `DEEPSEEK_API_KEY` and `DEEPSEEK_MODEL` using placeholders only. |
| `.gitignore` | Exclude `.env`, `.venv/`, Python/test caches, and local `prompts/` data if Git is used for application code later. |
| `README.md` | Explain setup, uv commands, example execution, and manually creating or activating local prompt versions. |
| `ticket_assistant/models.py` | Define Pydantic models for prompt records, active selections, field results, and final analysis. |
| `ticket_assistant/prompt_store.py` | Read safe YAML, reject duplicate keys, resolve versions, and validate file contents. It does not write prompt files. |
| `ticket_assistant/rendering.py` | Validate template inputs and render the existing `{{ variable }}` syntax with strict missing-variable handling. |
| `ticket_assistant/service.py` | Configure LangChain's DeepSeek client, run the three field calls, validate results, and attach resolved version metadata. |
| `prompts/active.yaml` | Select one independently active version for each field. |
| `prompts/<field>/vNNN.yaml` | Preserve one complete prompt version for one field. |
| `examples/ticket.txt` | Provide a fictional customer ticket for manual use. |
| `tests/` | Verify storage, rendering, model response handling, and the script without a real API key. |

## Runtime flow

`main.py` reads input and configuration, then delegates analysis to `service.py`. The service reads the active prompts through `prompt_store.py`, renders them through `rendering.py`, and calls DeepSeek through LangChain. Pydantic models validate the boundaries and collect the final result.

`prompt_store.py` and `rendering.py` do not depend on DeepSeek. They can be used and tested without credentials or network access.

## Local data and configuration

- The three field directories are separate histories. Equal version numbers across fields do not imply a shared release.
- Seed the sample local YAML files during the later implementation stage. Nothing in this plan requires committing them to Git.
- Create `.env` locally during setup; it is not part of the prompt history.
- uv creates `.venv/` during installation. It is not application source or prompt history.
- Tests create their own temporary YAML data so they do not depend on a developer's local active selections.

For schemas, behavior, implementation phases, and acceptance criteria, see [PLAN.md](PLAN.md).

For detailed implementation tasks and stage completion criteria, see [todo.md](todo.md).
