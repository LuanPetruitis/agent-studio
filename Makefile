.DEFAULT_GOAL := help
.PHONY: help vault-key up down logs ps db model measure-search migrate migration format check check-backend check-demo check-frontend

help: ## Show this help
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F ':.*## ' '{printf "  %-16s %s\n", $$1, $$2}'

.env:
	cp .env.example .env

vault-key: .env ## Create the master key of the vault in .env, if there is none
	@grep -qE '^VAULT_KEYS=.+' .env || { \
		key=$$(openssl rand -base64 32) && \
		printf '\n# Encrypts the saved API keys. Keep a copy: without it they cannot be read\nVAULT_KEYS=%s\n' "$$key" >> .env && \
		echo "Created VAULT_KEYS in .env"; }

up: .env vault-key ## Build and start everything, then wait until it is healthy
	docker compose up --build --detach --wait

down: ## Stop everything (data is kept)
	docker compose down

logs: ## Follow the logs of all services
	docker compose logs --follow

ps: ## Show the state of the services
	docker compose ps --all

db: .env ## Start only the database
	docker compose up --detach --wait db

model: ## Download the embedding model used by the tests (0.6 GB, only once)
	cd backend && uv run python scripts/download_model.py

measure-search: db model ## Measure the search with questions about real documents
	cd backend && uv run python -m evals.measure_search --failures

migrate: db ## Apply pending migrations
	docker compose up --build migrate

migration: ## Create a migration from model changes: make migration m="add agents table"
	cd backend && uv run alembic revision --autogenerate -m "$(m)"

format: ## Format and auto-fix the backend code
	cd backend && uv run ruff format . && uv run ruff check --fix .

check: check-backend check-demo check-frontend ## Run every check: lint, types, tests and build

check-backend: db model ## Lint, type-check and test the backend
	cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest

check-demo: ## Lint, type-check and test the demo API
	cd demo-apis && uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest

check-frontend: ## Lint, type-check, test and build the frontend
	cd frontend && npm run lint && npm run typecheck && npm test && npm run build
