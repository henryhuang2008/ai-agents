# Python Repository Engineering Standards

## Scope and precedence

- Read the repository's own `AGENTS.md`, `README.md`, build configuration, and relevant source files before changing code.
- Apply the closest scoped instructions. More specific project or subdirectory instructions take precedence over this template.
- Treat project-specific frameworks, dependencies, commands, layouts, and verification gates as the source of truth.
- Stay within the requested scope. Do not introduce dependencies, refactor unrelated code, rename files, or change public behavior without approval.

## Project discovery

- Identify the package manager and project tools from `pyproject.toml`, `uv.lock`, `poetry.lock`, `Pipfile`, `requirements*.txt`, Makefiles, tox/nox configuration, or existing scripts.
- Use `uv` by default for Python environments, dependency resolution, lockfiles, and command execution (`uv sync`, `uv lock`, `uv run`). If an existing project declares another package manager, keep using it unless the user requests a migration.
- Match the repository's Python version, test framework, formatter, linter, and type checker.
- Inspect nearby implementations and tests before adding a new pattern.
- Check whether the project uses a source layout such as `src/`, a flat package layout, or application modules. Preserve the existing layout.

## Workflow

- Ask concise clarifying questions when requirements, boundaries, data shapes, behavior, or file locations are materially unclear.
- For meaningful architecture trade-offs, briefly explain the options and choose the least complex approach that fits existing conventions.
- Make minimal, complete, surgical changes directly related to the request.
- Preserve existing behavior unless the task explicitly changes it.
- Do not alter existing tests merely to make a failing implementation pass.
- Do not use timing delays, fixed sleeps, or test-only bypasses to hide concurrency or startup defects.

## Coding conventions

- Prefer the Python standard library unless a third-party dependency already provides a needed capability.
- Use clear names and small, focused modules. Prefer obvious code over abstraction.
- A readable 15-line function with clear names is preferable to an unnecessary abstraction with several classes.
- Avoid premature abstraction. Duplicate a small pattern until a shared helper has a clear, repeated use.
- Prefer extraction at a real third caller or when a helper represents a clear responsibility, not from a hypothetical future need.
- Keep functions and classes focused on one responsibility.
- Prefer flat control flow and guard clauses over deeply nested conditionals.
- Do not add error handling for states that cannot occur in trusted internal code or are guaranteed by framework boundaries.
- Validate at boundaries: HTTP or CLI input, external API responses, database writes, and untrusted parsing.
- Do not add backward-compatibility shims unless explicitly requested.
- Do not add feature flags speculatively.
- Add comments only for non-obvious intent or constraints. Never restate what the code does.
- Remove stale TODOs and keep public documentation synchronized with behavior.
- Follow existing naming and formatting conventions. Do not reformat unrelated files.

## Typing and data structures

- Match the project's supported Python version and typing style.
- Add type hints to public APIs and module-level APIs where they improve correctness.
- Prefer precise types over `Any`. For untrusted external data, validate at boundaries with the project's established model or validation library.
- Use Pydantic, dataclasses, TypedDict, NamedTuple, attrs, NumPy structures, or framework-native models when appropriate to the project. Do not require Pydantic or dataclasses for every Python project.
- Do not pass undocumented raw dictionaries across internal layers unless the project already uses that pattern.

## Architecture

Follow the repository's established architecture. A typical web application may separate routes, services, repositories, domain models, configuration, utilities, dependencies, and third-party integrations, but these directories are not required for every Python project.

When layered architecture is used:

- Keep HTTP, CLI, framework, and serialization concerns at boundaries.
- Keep business logic independent of route and framework details where practical.
- Keep third-party SDK setup and provider-specific adaptation in integration modules.
- Keep reusable helpers independent of provider SDKs and application-specific behavior.
- Inject external clients and resources when it improves lifecycle management or testing.
- Avoid circular imports and dependency cycles.

Do not assume FastAPI, Django, SQLAlchemy, Alembic, Pydantic, or another framework unless the project declares it.

## Configuration and secrets

- Use one typed or centralized settings module when the project has a configuration layer.
- Read environment variables only in configuration/bootstrap code unless a framework explicitly requires otherwise.
- Never hardcode credentials or expose secrets in source, logs, prompts, reports, tests, or committed examples.
- Fail fast on missing required configuration instead of silently substituting unsafe defaults.
- Preserve existing `.env` files and update `.env.example` or equivalent documentation when configuration changes.
- Do not edit or print secret-bearing files unless the task explicitly requires it.

## Dependencies

- Default to the standard library or an existing dependency when a small wrapper would add no meaningful correctness or maintainability benefit.
- Every dependency carries bundle, supply-chain, upgrade, and maintenance costs.
- Prefer dependencies for genuinely difficult problems such as HTTP clients, parsers, database drivers, ORM and migration tools, authentication, or provider SDKs.
- Avoid helper libraries that wrap a few lines of stdlib or platform APIs, framework-sized abstractions around a simple function, and duplicate convenience layers over an existing dependency.
- Use the repository's declared package manager and lockfile.
- In a `uv` project, run Python tools through `uv run` and update dependencies through `uv`; do not use direct `pip` or manual virtual environment commands for routine project work.
- Prefer the standard library and dependencies already installed in the project.
- Do not add, remove, or upgrade dependencies unless the user explicitly requests dependency changes or the repository's environment is missing a package already declared in its manifest.
- Before proposing or adding a dependency, determine what it provides that cannot be implemented clearly with less than roughly 30 lines, how often it will be used, and whether its maintenance and transitive dependencies are acceptable.
- Never replace a declared package manager or silently change lockfile files.
- Run dependency commands only with the package manager required by the repository.

## Async and resource safety

- Match the project's concurrency model.
- Keep blocking I/O, such as filesystem access or synchronous network calls, out of async request paths unless the project provides a validated bridge.
- Manage sessions, clients, streams, files, and connections with explicit lifecycle or context management.
- Set appropriate timeouts for network calls.
- Prevent unbounded retries, resource leaks, and N+1 queries.
- Catch only specific exceptions that the code can handle; do not add empty catches or blanket `Exception` handlers.
- Keep exception scope limited to the I/O or operation that can fail.
- Raise domain or operation-specific errors when appropriate and translate them to framework responses at the boundary.

## Database and migrations

Apply these rules only when the project uses a database:

- Use the project's ORM, query builder, migration tool, and schema conventions.
- Prevent lazy-loading and query-count regressions in asynchronous code.
- Validate migrations against representative and rollback scenarios when practical.
- Never edit an applied migration in place; add a new migration for schema changes.
- Review autogenerated migrations before applying or committing them.
- Use bound parameters or the ORM's query API. Never build executable SQL from untrusted interpolation.
- Keep transaction ownership at the application's service or unit-of-work boundary, not in reusable low-level helpers.

## Testing

- Add or update the smallest tests that cover the requested behavior and meaningful edge cases.
- Follow the repository's test layout and fixtures.
- Prefer focused unit tests, mock external boundaries, and avoid network or database access unless integration tests are intended.
- Use existing test markers and suites instead of creating a parallel test strategy.
- Test public behavior and failure contracts, not implementation trivia or constants.
- Never weaken, delete, or rewrite tests to force a green result.
- Keep integration tests credential-aware and separate from fast offline suites.
- Use the project's test runner rather than assuming pytest or another framework.

## Verification

Before finishing a code change:

1. Discover the repository's configured format, lint, type-check, and test commands.
2. Run the smallest relevant formatter, linter, type checker, and test covering the modified behavior.
3. Escalate to the broader suite when changes affect shared APIs, integrations, migrations, or configuration.
4. Use file-scoped checks when supported, but do not allow an auto-fixer to modify unrelated files.
5. Report the exact commands run and clearly distinguish passing checks from unavailable checks.

Run verification with the repository's declared package manager and virtual environment.

## Git and generated files

- Inspect local changes before editing if shared or generated files may already be in progress.
- Do not revert or overwrite unrelated user changes.
- Do not run destructive Git operations unless explicitly requested.
- Do not create commits or modify commit history unless the user explicitly requests it.
- When creating a commit after explicit request, use a descriptive message and include the repository-required trailer or follow project instructions.
- Keep generated reports, databases, caches, and build output out of source changes unless they are intentional deliverables.
- Never commit credentials or generated secrets.
