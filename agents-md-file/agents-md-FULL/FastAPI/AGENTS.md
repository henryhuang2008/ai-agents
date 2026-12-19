# FastAPI Repository Engineering Standards

## Scope and precedence

- Read this file, the repository's `AGENTS.md`, `README.md`, build configuration, and relevant source files before changing code.
- Apply the closest scoped instructions. More specific project or subdirectory instructions take precedence.
- Use FastAPI, Pydantic, and the project's existing database, migration, HTTP, test, and package-management tools.
- Stay within the requested scope. Do not introduce dependencies, refactor unrelated code, rename files, or change public behavior without approval.

## Project discovery

- Identify the package manager and supported Python version from `pyproject.toml`, lockfiles, Makefiles, or existing scripts.
- Inspect nearby routes, services, repositories, models, tests, and configuration before adding a new pattern.
- Preserve the existing source layout unless the user explicitly requests scaffolding or a layout change.

## Project layout

For a new or explicitly scaffolded FastAPI project, use this layered layout:

```text
src/<package_name>/
├── main.py
├── routes/          # APIRouters and HTTP request/response handling
├── services/        # Business logic and orchestration
├── repositories/    # Database queries and external data access
├── models/          # ORM models and Pydantic schemas
├── config/          # Typed settings and application configuration
├── utils/           # Reusable, provider-independent helpers
├── lib/             # Third-party SDK integrations and low-level adapters
└── dependencies/    # FastAPI dependency providers and application wiring
tests/
├── test_routes/
├── test_services/
├── test_repositories/
├── test_config/
├── test_utils/
├── test_lib/
└── test_dependencies/
```

- Keep route modules focused on HTTP parsing, authorization, service calls, and response schemas.
- Keep business logic and transaction boundaries in services.
- Keep SQLAlchemy queries and external HTTP calls in repositories or low-level adapters.
- Repositories must not commit transactions.
- Services must not depend on `fastapi.Request`, `HTTPException`, or route objects.
- Models must not perform HTTP, orchestration, or application-wiring work.
- Dependencies compose settings, clients, repositories, and services without becoming a shared implementation layer.

## Dependency boundaries

- Use unidirectional dependencies: `routes -> services -> repositories -> models`.
- `lib/` may use `config/` and `utils/`, but must not depend on routes, services, repositories, or dependency wiring.
- `utils/` must remain provider-independent and reusable.
- Inject clients and repositories into services when it improves lifecycle management or testing.
- Do not import application configuration or environment variables directly inside modules when a centralized settings module exists.

## Function and code style

- Prefer clear, small functions with one responsibility.
- A readable 15-line function with clear names is preferable to an unnecessary abstraction with several classes.
- Prefer guard clauses and flat control flow.
- Avoid premature abstraction and unrelated refactoring.
- Prefer extraction at a real third caller or when a helper represents a clear responsibility, not from a hypothetical future need.
- Do not add error handling for states that cannot occur in trusted internal code or are guaranteed by framework boundaries.
- Validate at boundaries: HTTP input, external API responses, database writes, and untrusted parsing.
- Do not add backward-compatibility shims unless explicitly requested.
- Do not add feature flags speculatively.
- Add comments only for non-obvious intent or constraints.
- Follow existing naming, formatting, and import conventions.
- Add type hints to public functions and module-level APIs.
- Use Pydantic `BaseModel` for request and response boundaries unless the repository defines a different boundary-model convention.
- Prefer `@dataclass(slots=True)` for internal domain objects when a dataclass is clearer than a Pydantic model.
- Never pass undocumented raw dictionaries across internal layers.

## Configuration and secrets

- Centralize all environment settings in a typed settings module such as `src/<package_name>/config.py` or `src/<package_name>/config/settings.py`.
- Do not call `os.getenv`, `load_dotenv`, or SDK-specific environment readers directly outside the settings module.
- If a third-party SDK reads environment variables directly, mirror those values in the settings module and pass them into the SDK explicitly.
- Fail fast when required configuration is missing.
- Never hardcode credentials or expose secrets in source, logs, prompts, reports, tests, or committed examples.
- Preserve existing `.env` files and update `.env.example` or the equivalent template when configuration changes.
- Do not add silent fallbacks that hide real configuration errors.
- Do not edit or print secret-bearing files unless explicitly required.

## Dependencies

- Default to the standard library or an existing dependency when a small wrapper would add no meaningful correctness or maintainability benefit.
- Every dependency carries bundle, supply-chain, upgrade, and maintenance costs.
- Prefer dependencies for genuinely difficult problems such as ASGI servers, HTTP clients, SQL drivers, parsers, provider SDKs, ORMs, migrations, and authentication.
- Avoid helper libraries that wrap a few lines of stdlib or platform APIs, framework-sized abstractions around a simple function, and duplicate convenience layers over an existing dependency.
- Use the repository's declared package manager and lockfile.
- Prefer dependencies already installed in the project.
- Do not add, remove, or upgrade dependencies unless the user explicitly requests dependency changes or the repository environment is missing a package already declared in its manifest.
- Before proposing or adding a dependency, determine what it provides that cannot be implemented clearly with less than roughly 30 lines, how often it will be used, and whether its maintenance and transitive dependencies are acceptable.
- Never replace a declared package manager or silently change lockfile files.

## FastAPI and API safety

- Use `async def` for route handlers and I/O-bound application functions.
- Keep blocking I/O out of the event loop.
- Validate external and HTTP input at boundaries with Pydantic or the project's validation layer.
- Translate domain and external-service errors into FastAPI responses in routes or exception handlers.
- Catch only specific expected exceptions at the narrowest I/O operation that can fail.
- Set HTTP and network timeouts explicitly.
- Do not create custom response envelope classes or expose internal database or SDK objects directly.
- Manage database sessions, HTTP clients, and external clients through lifespan resources or FastAPI dependencies.

## Database and migrations

- Use the project's ORM and migration tool.
- For SQLAlchemy 2.0 projects, use `Mapped[...]`, `mapped_column(...)`, and `select(...)`.
- Never use legacy `session.query(...)`.
- Use explicit eager loading or equivalent query techniques to prevent N+1 queries in asynchronous code.
- Use transactions with explicit commit ownership in the service layer.
- Never edit an applied migration in place; add a new migration for schema changes.
- Review autogenerated migrations before applying or committing them.
- Use bound parameters or ORM query APIs. Never interpolate untrusted values into raw SQL.

## Testing

- Use the repository's test runner and existing fixtures.
- Mirror the source layout under `tests/`.
- Prefer focused unit tests and mock external boundaries.
- Keep fast tests independent of network access and live databases.
- Mark and separate integration tests when the repository defines that convention.
- Test public HTTP behavior, service contracts, validation, retrieval, migrations where relevant, and external-error handling.
- Never weaken, delete, or rewrite tests to force a green result.

## Verification

Before finishing a code change:

1. Discover the repository's configured format, lint, type-check, migration, and test commands.
2. Run the smallest relevant checks for each modified file.
3. Escalate to the broader suite for shared APIs, database changes, configuration changes, or dependency updates.
4. Use file-scoped checks when supported, but do not allow an auto-fixer to modify unrelated files.
5. Report exact commands run and clearly distinguish passing checks from unavailable checks.

## Git and generated files

- Inspect local changes before editing if shared or generated files may already be in progress.
- Do not revert or overwrite unrelated user changes.
- Do not run destructive Git operations unless explicitly requested.
- Do not create commits or modify commit history unless explicitly requested.
- Keep generated reports, databases, caches, and build output out of source changes unless they are intentional deliverables.
- Never commit credentials or generated secrets.
