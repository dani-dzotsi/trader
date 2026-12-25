.PHONY: help setup db-up db-down db-logs db-ps migrate api test test-unit test-integration lint format check check-mt5 run-bot-once run-bot frontend-install frontend-dev frontend-build

SHELL := /bin/bash

help: ## Show available make targets
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}'

setup: ## Sync Python dependencies with uv and create .env if missing
	uv sync --python 3.13
	@test -f .env || cp .env.example .env

db-up: ## Start local PostgreSQL container
	docker compose up -d
	docker compose ps

db-down: ## Stop local PostgreSQL container
	docker compose down

db-logs: ## Tail PostgreSQL container logs
	docker compose logs -f database

db-ps: ## Show PostgreSQL container status
	docker compose ps

migrate: ## Apply Alembic database migrations
	uv run alembic upgrade head

api: ## Run FastAPI development server
	uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

test: ## Run full pytest suite (unit + integration)
	uv run pytest -v

test-unit: ## Run unit tests only
	uv run pytest -v tests/unit

test-integration: ## Run integration tests only
	uv run pytest -v tests/integration

lint: ## Run Ruff linter
	uv run ruff check .

format: ## Format code with Ruff
	uv run ruff format .

check: lint test ## Run linter and full test suite

check-mt5: ## Run Windows MT5 demo diagnostic script
	uv run python -m scripts.check_mt5

run-bot-once: ## Run a single mock trading loop cycle
	uv run python -m scripts.run_bot --once

run-bot: ## Run continuous mock trading loop (safe/disabled unless configured)
	uv run python -m scripts.run_bot

frontend-install: ## Install React + TypeScript dashboard dependencies
	cd frontend && npm install

frontend-dev: ## Run Vite React dashboard dev server
	cd frontend && npm run dev

frontend-build: ## Type-check and build React dashboard
	cd frontend && npm run build
