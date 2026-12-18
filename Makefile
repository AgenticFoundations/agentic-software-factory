MEMBERS = apps/control_plane apps/project_runtime apps/sandbox_runtime packages/contracts packages/model_client packages/http
SKYLOS_RULES = SKY-U001,SKY-U002,SKY-U003,SKY-U004,SKY-Q302,SKY-Q306
# Approved vulnerabilities: add `--ignore-vuln <ID>` here, each with a TODO linking its ticket.
AUDIT_IGNORE =
# The apps read only the environment; development takes it from .env, exporting only ASF_*
# settings. Sourced in a subshell first, so values may refer to other keys of the file.
DEV_ENV = eval "$$(set -a; . ./.env; export -p | grep -E '^export ASF_')";
ALEMBIC = $(DEV_ENV) uv run alembic -c apps/control_plane/alembic.ini
WEB_DIR = apps/web
COMPOSE = docker compose -f infrastructure/compose/compose.yaml --env-file .env
DEV_CLUSTER = asf-dev

.DEFAULT_GOAL := help
.PHONY: help install fix test check build dev dc-up dc-down db-revision db-reset

help: ## Show this help
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-12s %s\n", $$1, $$2}'

install: ## Install dependencies
	uv sync
	pnpm --dir $(WEB_DIR) install

fix: ## Auto-fix lint issues and format
	uv run ruff check --fix .
	uv run ruff format .
	pnpm --dir $(WEB_DIR) fix

test: ## Run tests
	uv run pytest
	pnpm --dir $(WEB_DIR) test

check: ## Lint, format, types, secrets, dead code, duplication, boundaries, dependencies, vulnerabilities, tests, API client drift, web checks
	uv run ruff check .
	uv run ruff format --check .
	uv run pyright
	uv run skylos secrets-history . --strict
	git ls-files -z ':!.secrets.baseline' ':!uv.lock' ':!$(WEB_DIR)/pnpm-lock.yaml' ':!.agents' ':!skills-lock.json' | xargs -0 uv run detect-secrets-hook --baseline .secrets.baseline
	uv run skylos apps packages --exclude $(WEB_DIR) --quality --select $(SKYLOS_RULES) --format concise --no-upload
	uv run pylint apps packages
	uv run lint-imports
	@for d in $(MEMBERS); do echo "deptry $$d"; (cd $$d && uv run deptry src $$(test -d migrations && echo migrations)) || exit 1; done
	uv export --frozen --no-emit-workspace --quiet | uv run pip-audit --disable-pip -r /dev/stdin $(AUDIT_IGNORE)
	uv run pytest
	pnpm --dir $(WEB_DIR) generate:api
	@test -z "$$(git status --porcelain -- $(WEB_DIR)/src/api/generated)" || { git status --short -- $(WEB_DIR)/src/api/generated; echo "The generated API client is out of date with the control plane; commit the regenerated files."; exit 1; }
	pnpm --dir $(WEB_DIR) check

build: ## Build the artifacts without publishing them: Python packages (wheels), the web UI, the container images
	uv build --all-packages --out-dir dist
	pnpm --dir $(WEB_DIR) build
	docker build -f infrastructure/docker/control-plane.Dockerfile -t asf-control-plane .
	docker build -f infrastructure/docker/runtime.Dockerfile -t asf-runtime .
	docker build -f infrastructure/docker/sandbox.Dockerfile -t asf-sandbox .

dev: dc-up ## Start dependencies, migrate, run the API, the project runtime and the web UI with hot reload (UI http://127.0.0.1:5173, API docs :8000/docs, runtime :8001)
	$(ALEMBIC) upgrade head
	$(DEV_ENV) \
	ASF_LOG_FORMAT=console uv run uvicorn asf_control_plane.main:create_app --factory --reload --host 127.0.0.1 --port 8000 & \
	uv run uvicorn asf_project_runtime.main:create_app --factory --reload --host 127.0.0.1 --port 8001 & \
	pnpm --dir $(WEB_DIR) dev --host 127.0.0.1 --port 5173 --strictPort & \
	trap 'kill 0' INT TERM; wait

dc-up: ## Start dev dependencies (Postgres, local Kubernetes cluster)
	$(COMPOSE) up -d --wait
	if k3d cluster list $(DEV_CLUSTER) >/dev/null 2>&1; then k3d cluster start $(DEV_CLUSTER); else k3d cluster create --config infrastructure/k3d/dev-cluster.yaml; fi

dc-down: ## Stop dev dependencies, keeping their data
	$(COMPOSE) down
	if k3d cluster list $(DEV_CLUSTER) >/dev/null 2>&1; then k3d cluster stop $(DEV_CLUSTER); fi

db-revision: dc-up ## Create a migration from model changes: make db-revision MSG="add projects"
	$(ALEMBIC) upgrade head
	$(ALEMBIC) revision --autogenerate -m "$(MSG)"

db-reset: ## Wipe the dev database and local cluster; the next make dev recreates them
	$(COMPOSE) down -v
	if k3d cluster list $(DEV_CLUSTER) >/dev/null 2>&1; then k3d cluster delete $(DEV_CLUSTER); fi
