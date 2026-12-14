.PHONY: up down backend-check frontend-check smoke seed ingest data-smoke postgres-check init-env migration-check verify-fresh static-up

init-env:
	uv run --no-project --python 3.12 python backend/scripts/init_env.py

static-up:
	docker compose -f compose.yaml -f compose.static.yaml up -d --build --wait

migration-check:
	cd backend && uv run python -m tests.runners.migrations

verify-fresh:
	cd backend && uv run python -m tests.runners.fresh_stack --browser

up:
	docker compose up -d --build

down:
	docker compose down

backend-check:
	cd backend && uv run ruff check app db ingest scripts tests migrations
	cd backend && uv run ruff format --check app db ingest scripts tests migrations
	cd backend && uv run mypy app db ingest scripts tests/smoke tests/live tests/runners
	cd backend && uv run pytest -q

frontend-check:
	cd frontend && npm run lint
	cd frontend && npm run build

smoke:
	cd backend && uv run python -m tests.smoke.api

seed:
	docker compose exec api python -m db.seed --all

ingest:
	docker compose exec api python -m ingest.runbooks --source /workspace/data/runbooks

data-smoke:
	cd backend && uv run python -m tests.smoke.data

postgres-check:
	cd backend && uv run python -m tests.runners.postgres
