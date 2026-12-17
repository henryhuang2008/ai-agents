# Project scope

Use only the current project folder for project context. Treat an empty folder as a new project.

Run Git commands or read `.git` metadata only when the user explicitly asks for Git work. This includes `git status`, which can discover a parent repository. Keep any authorized Git work within this project unless the user explicitly expands the scope.

Access Git history through GitHub or other connectors only when the user explicitly asks.

## Implementation

- Begin writing code or scaffolding when the user requests implementation. Follow [the project plan](docs/PLAN.md), [the stage checklist](docs/todo.md), and [the folder layout](docs/PROJECT_STRUCTURE.md).
- Build the taxi case first. Create folders and modules as their stages need them. Put Python code in `src/cot_patterns/`, mock JSON data in `mock_data/<case>/`, documentation in `docs/`, and generated references, runs, and reports in their respective `generated_outputs/` subdirectories.
- Keep the CLI, DeepSeek setup, LangGraph workflows, case tools, evaluation, and reporting in their designated modules. Pass references to evaluation and reporting after model runs finish.
- Use local mock data for all cases. Use LangGraph for workflow orchestration and `ChatDeepSeek` for model calls.

## DeepSeek credentials

- The user will supply `DEEPSEEK_API_KEY` later. Support the process environment and a user-managed `.env` at the project root. Process environment variables take precedence. Use `DEEPSEEK_MODEL` to select the model.
- Leave the user's `.env` to them. Keep the API key out of source files, documentation, prompts, logs, and generated artifacts.
- Require the key only for a command that calls DeepSeek. Reference calculations and report generation use local files and work without credentials. Leave live model runs pending until the user supplies the key.
