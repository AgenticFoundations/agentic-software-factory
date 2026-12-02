COMPOSE = docker compose -f infrastructure/compose/compose.yaml --env-file .env

.DEFAULT_GOAL := help
.PHONY: help install fix format lint typecheck test check build clean dc-up dc-down dc-logs dc-ps dc-build

help: ## Show this help
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-10s %s\n", $$1, $$2}'

install: ## Install dependencies
	uv sync

fix: ## Auto-fix lint issues and format
	uv run ruff check --fix .
	uv run ruff format .

format: ## Format code
	uv run ruff format .

lint: ## Lint code
	uv run ruff check .

typecheck: ## Type-check code
	uv run pyright

test: ## Run tests
	uv run pytest

check: ## Run everything CI runs
	uv run ruff check .
	uv run ruff format --check .
	uv run pyright
	uv run pytest

build: ## Build Python packages (wheels)
	uv build --all-packages --out-dir dist

clean: ## Remove caches and build output
	rm -rf dist .pytest_cache .ruff_cache
	find . -name __pycache__ -not -path './.venv/*' -prune -exec rm -rf {} +

dc-up: ## Start all compose services
	$(COMPOSE) up -d

dc-down: ## Stop all compose services
	$(COMPOSE) down

dc-logs: ## Follow logs of all services
	$(COMPOSE) logs -f

dc-ps: ## List compose services
	$(COMPOSE) ps

dc-build: ## Build compose images
	$(COMPOSE) build
