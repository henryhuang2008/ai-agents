## Project Overview
* **Type**: Python Backend Service (Python 3.12+)
* **Dependency & Environment Manager**: `uv` (Never use `pip`, `poetry`, `conda`, or `virtualenv` directly).
* **LLM Provider**: DeepSeek API (OpenAI-compatible SDK via `https://deepseek.com`).
* **Embedding Provider**: Alibaba Cloud Model Studio / bailian (`https://aliyun.com`, OpenAI-compatible endpoint via `https://aliyuncs.com`, e.g., `text-embedding-v3`).

## Project Structure
*(Keep this directory tree and `docs/STRUCTURE.md` synchronized with the actual codebase once `docs/TODO.md` is complete)*
```text
.
������ AGENTS.md               # Agent instructions and architecture reference
������ docs/                   # Project planning, tasks, and architecture docs
��   ������ PLAN.md             # Project implementation plan
��   ������ TODO.md             # Step-by-step task checklist
��   ������ STRUCTURE.md        # Final documented project structure
������ pyproject.toml          # Project metadata and uv dependencies
������ uv.lock                 # Locked dependency versions
������ .env                    # Environment variables (gitignored)
������ main.py                 # Direct Python script entry point (or src/main.py)
������ src/                    # Core application modules
������ tests/                  # Pytest test suite
```

### Pattern-Reflection child project

Completed layout (2026-12-13); see
[the full structure](Pattern-Reflection/docs/STRUCTURE.md).
This child project uses LangChain DeepSeek and mock business tools, without embeddings.

```text
Pattern-Reflection/
  main.py
  README.md
  pyproject.toml
  uv.lock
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
```

### Pattern-Classification-Routing child project

Simplified implementation completed and verified (2026-12-13); see
[the full structure](Pattern-Classification-Routing/docs/STRUCTURE.md).
This child project uses LangChain chat models through LLMClient, one joint safety/multi-intent classifier,
explicit if/elif agent routing, and read-only mock tools. No embeddings, RAG, LiteLLM, or LangGraph.

```text
Pattern-Classification-Routing/
  main.py
  README.md
  pyproject.toml / uv.lock
  src/routing_classification/
    classification.py
    router.py
    workflow.py
    core/config.py, schemas.py, contracts.py, errors.py
    integrations/llm.py
    agents/base.py, order.py, product.py, support.py
    tools/mock_data.py, orders.py, products.py, support.py
  scripts/smoke.py
  tests/
    conftest.py, fakes.py
    test_classification.py, test_router.py, test_tools.py
    test_agents.py, test_workflow.py, test_llm.py, test_main.py
  docs/
    plan.md, todo.md, STRUCTURE.md
    architecture.md, configuration.md, verification.md, live-smoke.json
```


### Model-Routing child project

Local email rewrite script with LangChain, the LiteLLM SDK Router, DeepSeek, Groq,
and local email and phone redaction. See [the full structure](Model-Routing/docs/STRUCTURE.md).

```text
Model-Routing/
  main.py
  config.yaml
  pyproject.toml / uv.lock
  src/email_rewriter/
    workflow.py
    core/
      redaction.py
      settings.py
    integrations/
      litellm_router.py
  tests/
    test_rewriter.py
    test_routing.py
  docs/
    litellm-integration-plan.md
    todo.md
    STRUCTURE.md
```

### MCP child project

Implemented and verified on 2026-12-13; see
[the actual structure](MCP/docs/STRUCTURE.md) and
[verification](MCP/docs/verification.md).
FastAPI hosts the official MCP SDK with Streamable HTTP/SSE responses.
A LangChain/DeepSeek client discovers two read-only tools backed by mock dictionaries.
Registry feasibility is documented; public publication is deferred.

```text
MCP/
  README.md
  pyproject.toml, uv.lock
  .gitignore
  mcp/
    pyproject.toml
    order_mcp/
      __init__.py, server.py, tools.py, mock_data.py, schemas.py
  agent/
    pyproject.toml, .env.example, __init__.py, main.py, client.py, settings.py
  tests/
    test_tools.py, test_mcp.py, test_agent.py
  docs/
    PLAN.md, todo.md, STRUCTURE.md, architecture.md
    registry.md, verification.md, live-smoke.json
    implementation-plan.md, project-structure.md
```

---

## Essential Commands

### Environment & Dependencies
* **Sync dependencies**: `uv sync`
* **Add a dependency**: `uv add <package>`
* **Add a dev dependency**: `uv add --dev <package>`

### Execution (Script Entry Point Only)
* **Run the application**: `uv run python main.py` *(or `uv run python src/main.py`)*
* **Note**: Do **not** build or use CLI entry points (e.g., no `typer`, `click`, `argparse`, or `[project.scripts]` in `pyproject.toml`). Keep execution strictly via direct Python scripts.

### Quality Checks & Testing
* **Run tests**: `uv run pytest`
* **Run linter & formatter**: `uv run ruff check --fix . && uv run ruff format .`
* **Type checking**: `uv run pyright` *(or `uv run mypy .`)*

---

## Mandatory Workflow: Plan -> Execute -> Sync Docs
1. **No Code Before Planning**:
   * Do **not** create, modify, or write any `.py` source files until `docs/PLAN.md` and `docs/TODO.md` have been created and approved by the user.
2. **Planning Phase**:
   * Create the `docs/` directory if it does not exist.
   * Draft the architectural plan in `docs/PLAN.md` and generate `docs/TODO.md` with clear, actionable checkboxes.
   * Wait for explicit user confirmation on `docs/PLAN.md` and `docs/TODO.md` before moving to implementation.
3. **Execution Phase**:
   * Implement tasks step-by-step according to `docs/TODO.md`, updating checkboxes (`[x]`) as each task is verified.
4. **Completion & Documentation Sync**:
   * Once all checkboxes in `docs/TODO.md` are marked complete (`[x]`) and tests pass:
     * Update `docs/STRUCTURE.md` with the complete final directory tree and module descriptions.
     * Update the **Project Structure** section in this `AGENTS.md` file to match the actual codebase.

---

## Engineering Rules for AI Agents

1. **AI & Embedding Integration**:
   * Use the official `openai` Python SDK configured with separate base URLs and API keys for DeepSeek (`DEEPSEEK_API_KEY`) and Alibaba Cloud Bailian/DashScope (`DASHSCOPE_API_KEY`).
   * Never hardcode API keys; always load them from `.env` (e.g., via `pydantic-settings` or `python-dotenv`).
2. **Environment Consistency**:
   * Always prefix Python execution commands with `uv run`.
   * Never manually edit `uv.lock`.
3. **Code Quality**:
   * Ensure all code passes `ruff` and type checks before marking a `docs/TODO.md` item complete.
   * Run `uv run pytest` after logic changes.
4. **Scope & Safety**:
   * Keep changes strictly bounded to the approved `docs/TODO.md`.
   * Ensure `.env` is listed in `.gitignore` and never expose secrets in logs or commits.