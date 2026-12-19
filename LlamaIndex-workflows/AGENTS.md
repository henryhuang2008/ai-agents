# Repository Engineering Standards

## Project Layout & Tooling
- **Package manager:** Always use `uv` (`uv run ...`, `uv add ...`). Never invoke bare `python`, `pip`, or `pytest`.
- **Dependencies:** Prefer Python 3.12+ standard library and installed stack (`fastapi`, `pydantic`, `httpx`, `sqlalchemy`, `alembic`). Do not run `uv add` for new packages without explicit approval.
- **Directory architecture (`src/your_package_name/`):**
  - `routes/` — FastAPI `APIRouter` endpoints only (parse HTTP input, call service, return response schema).
  - `services/` — Business logic, orchestration, and transaction boundaries (`session.commit()`).
  - `repositories/` — SQLAlchemy 2.0 `select(...)` queries and external `httpx` client wrappers (never commit here).
  - `models/` — SQLAlchemy 2.0 ORM tables (`Mapped[...]`) and Pydantic request/response schemas.
  - `config/` — Typed application settings, static constants and environment-specific configuration (e.g., model defaults, chunk sizes, timeouts and endpoint settings).
  - `utils/` — Reusable, provider-independent utility functions shared across modules (e.g., hashing, date formatting, text normalization and file helpers).
  - `lib/` — Third-party SDK integrations, client initialization and low-level adapters (e.g., DeepSeek, Bailian, Qdrant and LlamaIndex adapters).
  - `dependencies/` — Dependency injection and application wiring for FastAPI, including providers for settings, clients, repositories and services.
  - `tests/` — Mirrors `src/your_package_name/` (`test_routes/`, `test_services/`, `test_repositories/`, `test_config/`, `test_utils/`, `test_lib/`, `test_dependencies/`).

## Reference Patterns (Mirror These Styles)
- **Models & Schemas:** `src/your_package_name/models/user.py`
- **Repositories:** `src/your_package_name/repositories/user_repo.py`
- **Services:** `src/your_package_name/services/user_service.py`
- **Routes:** `src/your_package_name/routes/users.py`
- **Async DB Tests:** `tests/test_services/test_user_service.py`

## Function Design & Modularity
- **Strict size limit:** Keep every function under 20 lines of code (excluding docstrings and type annotations).
- **Single responsibility:** Each function does one clear task. Extract parsing, validation, and formatting into small `_private_helpers`.
- **Flat control flow:** Max nesting depth of 2. Use early returns (guard clauses) instead of nested `if/else` blocks.
- **Unidirectional dependencies:** `routes -> services -> repositories -> models`. Never import FastAPI `Request`/`HTTPException` inside `services/` or `repositories/`.
- **Configuration:** Centralize typed settings and shared constants in `config/`. Keep configuration independent of application layers and provider SDKs. Read credentials and deployment-specific values from environment variables or local environment configuration using Pydantic Settings. Never hardcode or commit secrets.
- **Shared utilities:** Keep `utils/` independent of application layers, provider SDKs and business logic. Extract helpers when they have a clear reusable purpose.
- **Third-party integrations:** Keep SDK configuration, client construction and provider-specific API adaptation in `lib/`. Services own orchestration, and repositories own domain-specific data access using the underlying clients. `lib/` may use `utils/` and configuration, while remaining independent of routes, services and repositories. Inject clients where needed to support resource lifecycle management and testing.
- **Dependency injection:** Use `dependencies/` to compose configured clients, repositories and services and expose typed FastAPI dependencies. Reuse application lifespan resources and manage request-scoped resources through dependencies when necessary. Routes may consume these dependency functions. Services, repositories, models, `config/`, `lib/` and `utils/` must remain independent of `dependencies/`.

## Types, Data & Database Safety
- **Modern typing:** Require Python 3.12+ type hints (`list[str]`, `X | None`, `type` aliases, generic `[T]` syntax) on all signatures.
- **SQLAlchemy 2.0 style:** Use `Mapped[...]` / `mapped_column(...)` models and `select(...)` statements. Never use legacy 1.x `session.query(...)`.
- **Session & N+1 discipline:** Use `AsyncSession` via `async with` or dependency injection. Always use explicit eager loading (`selectinload` / `joinedload`) instead of implicit lazy loading in async code.
- **Alembic migrations:** Never edit existing applied migration files; generate new revisions with `uv run alembic revision --autogenerate -m "..."` and inspect them before finalizing.
- **Structured models:** Use Pydantic `BaseModel` for API boundaries and `@dataclass(slots=True)` for internal domain objects. Never pass raw `dict[str, Any]` across layers.
- **Minimal `try/except` scope:** Wrap only the single I/O call that can fail (never whole functions), catch only specific expected exceptions (`SQLAlchemyError`, `IntegrityError`, `httpx.HTTPError`), and never use `try/except` where a simple guard check (`if x is None`) suffices. Never use bare `except:` or swallow `Exception`; raise domain exceptions in services/repositories and translate them to `HTTPException` in routes.
- **Resource & SQL hygiene:** Always pass `timeout=` to `httpx` calls and never interpolate f-strings into raw SQL (`text()`).

## Agent Guardrails
- **Minimal diffs:** Only modify files and functions directly needed for the task. Do not reformat or refactor unrelated code.
- **No reward hacking:** Never use `time.sleep()` or `asyncio.sleep()` to mask timing bugs, and never alter or delete existing tests just to force a green build.

## Verification Gates (Run Before Finishing)
Run these file-scoped checks on every modified file before responding:
1. `uv run ruff check --fix <file_path> && uv run ruff format <file_path>`
2. `uv run pyright <file_path>`
3. `uv run pytest <matching_test_path> -v`
