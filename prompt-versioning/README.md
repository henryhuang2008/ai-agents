# Prompt Versioning

This project demonstrates independent, local YAML prompt histories for a support-ticket assistant. Category, priority, and suggested reply prompts have separate versions and active selections; Pydantic validates prompt records and model responses.

## Setup

Requires Python 3.12:

```powershell
uv python install 3.12
uv sync
```

Copy `.env.example` to `.env` for a live DeepSeek run and set `DEEPSEEK_API_KEY`. `DEEPSEEK_MODEL` defaults to `deepseek-chat`.

## Run offline checks

```powershell
uv run pytest
```

The ordinary tests use temporary prompt data and fake model clients. They make no provider requests.

## Run the example

```powershell
uv run python main.py --ticket-file examples/ticket.txt
uv run python main.py --ticket "My order arrived damaged."
```

Provide exactly one of `--ticket` or `--ticket-file`. Prompt paths resolve from the project root, not the shell working directory.

Success prints validated JSON containing the category, priority, suggested reply, selected prompt versions, and configured model. Failures print to stderr and exit nonzero.

## Create and activate versions

1. Copy the field snapshot you want to change to the next filename, such as `prompts/category/v003.yaml`.
2. Update `field`, `version`, `created_at`, `change_note`, `prompt`, and `variables`.
3. Keep older snapshots unchanged.
4. Change only the relevant field in `prompts/active.yaml` to activate the new version.

To roll back category, set `fields.category` to `1` while leaving the priority and reply selections unchanged. Historical files remain available and are loaded by number.

Use the Python functions to inspect or load history:

```python
from ticket_assistant.prompt_store import list_versions, load_prompt, load_active_prompts

print(list_versions("category"))
print(load_prompt("category", 1))
print(load_active_prompts())
```

## Concepts

- **Field prompt versions** are complete snapshots in `prompts/<field>/vNNN.yaml`.
- **Shared application instructions** define response format and ticket-data handling in `ticket_assistant/service.py`.
- **Runtime model settings** such as model name, temperature, timeout, and retries are separate from YAML history.
- Local history is preserved on the filesystem and excluded from Git. Backups remain the user's responsibility.

Live verification is not part of the default test suite. A sample live run with `deepseek-chat` completed successfully with the available credential and returned structured Pydantic-validated results. Ordinary tests remain offline and make no provider requests.
