.DEFAULT_GOAL := help
.PHONY: help up down logs ps db migrate migration format check check-backend check-frontend

help: ## Show this help
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F ':.*## ' '{printf "  %-16s %s\n", $$1, $$2}'

.env:
	cp .env.example .env

up: .env ## Build and start everything, then wait until it is healthy
	docker compose up --build --detach --wait

down: ## Stop everything (data is kept)
	docker compose down

logs: ## Follow the logs of all services
	docker compose logs --follow

ps: ## Show the state of the services
	docker compose ps --all

db: .env ## Start only the database
	docker compose up --detach --wait db

migrate: db ## Apply pending migrations
	docker compose up --build migrate

migration: ## Create a migration from model changes: make migration m="add agents table"
	cd backend && uv run alembic revision --autogenerate -m "$(m)"

format: ## Format and auto-fix the backend code
	cd backend && uv run ruff format . && uv run ruff check --fix .

check: check-backend check-frontend ## Run every check: lint, types, tests and build

check-backend: db ## Lint, type-check and test the backend
	cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest

check-frontend: ## Lint, type-check, test and build the frontend
	cd frontend && npm run lint && npm run typecheck && npm test && npm run build
