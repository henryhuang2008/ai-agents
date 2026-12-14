## Project Overview
* **Type**: Python Backend Service (Python 3.12+)
* **Dependency & Environment Manager**: `uv` (Never use `pip`, `poetry`, `conda`, or `virtualenv` directly).
* **LLM Provider**: DeepSeek API (OpenAI-compatible SDK via `https://deepseek.com`).
* **Embedding Provider**: Alibaba Cloud Model Studio / bailian (`https://aliyun.com`, OpenAI-compatible endpoint via `https://aliyuncs.com`, e.g., `text-embedding-v3`).

## Project Structure
*(Keep this directory tree and `docs/STRUCTURE.md` synchronized with the actual codebase once `docs/TODO.md` is complete)*
```text
.
©À©¤©¤ AGENTS.md               # Agent instructions and architecture reference
©À©¤©¤ docs/                   # Project planning, tasks, and architecture docs
©¦   ©À©¤©¤ PLAN.md             # Project implementation plan
©¦   ©À©¤©¤ TODO.md             # Step-by-step task checklist
©¦   ©¸©¤©¤ STRUCTURE.md        # Final documented project structure
©À©¤©¤ pyproject.toml          # Project metadata and uv dependencies
©À©¤©¤ uv.lock                 # Locked dependency versions
©À©¤©¤ .env                    # Environment variables (gitignored)
©À©¤©¤ main.py                 # Direct Python script entry point (or src/main.py)
©À©¤©¤ src/                    # Core application modules
©¸©¤©¤ tests/                  # Pytest test suite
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