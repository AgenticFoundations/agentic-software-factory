MEMBERS = apps/control_plane packages/model_client packages/sandbox_client packages/evaluation services/sandbox_runtime packages/tool_registry packages/agent_harness
SKYLOS_RULES = SKY-U001,SKY-U002,SKY-U003,SKY-U004,SKY-Q302,SKY-Q306
# Approved vulnerabilities: add `--ignore-vuln <ID>` here, each with a TODO linking its ticket.
AUDIT_IGNORE =
SANDBOX_IMAGE = asf-sandbox:dev
CLUSTER = asf
PROJECT = demo
ALEMBIC = uv run alembic -c apps/control_plane/alembic.ini
COMPOSE = docker compose -f infrastructure/compose/compose.yaml --env-file .env

.DEFAULT_GOAL := help
.PHONY: help install fix test check build dev dc-up dc-down db-revision db-reset sandbox-image cluster-up cluster-down agent

help: ## Show this help
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-12s %s\n", $$1, $$2}'

install: ## Install dependencies
	uv sync

fix: ## Auto-fix lint issues and format
	uv run ruff check --fix .
	uv run ruff format .

test: ## Run tests
	uv run pytest

check: ## Run everything CI runs: lint, format, types, secrets, dead code, duplication, boundaries, dependencies, vulnerabilities, tests
	uv run ruff check .
	uv run ruff format --check .
	uv run pyright
	uv run skylos secrets-history . --strict
	git ls-files -z ':!.secrets.baseline' ':!uv.lock' | xargs -0 uv run detect-secrets-hook --baseline .secrets.baseline
	uv run skylos apps packages services --quality --select $(SKYLOS_RULES) --format concise --no-upload
	uv run pylint apps packages services
	uv run lint-imports
	@for d in $(MEMBERS); do echo "deptry $$d"; (cd $$d && uv run deptry src $$(test -d migrations && echo migrations)) || exit 1; done
	uv export --frozen --no-emit-workspace --quiet | uv run pip-audit --disable-pip -r /dev/stdin $(AUDIT_IGNORE)
	uv run pytest

build: ## Build Python packages (wheels)
	uv build --all-packages --out-dir dist

dev: dc-up ## Start dependencies, migrate, run the control plane with hot reload (http://127.0.0.1:8000/docs)
	$(ALEMBIC) upgrade head
	ASF_LOG_FORMAT=console uv run uvicorn asf_control_plane.main:create_app --factory --reload --host 127.0.0.1 --port 8000

dc-up: ## Start dev dependencies (Postgres)
	$(COMPOSE) up -d --wait

dc-down: ## Stop dev dependencies, keeping their data
	$(COMPOSE) down

db-revision: dc-up ## Create a migration from model changes: make db-revision MSG="add projects"
	$(ALEMBIC) upgrade head
	$(ALEMBIC) revision --autogenerate -m "$(MSG)"

db-reset: ## Wipe the dev database; the next make dev recreates it
	$(COMPOSE) down -v

sandbox-image: ## Build the sandbox image (and load it into k3d if the cluster runs)
	docker build -f infrastructure/docker/sandbox.Dockerfile -t $(SANDBOX_IMAGE) .
	@if k3d cluster get $(CLUSTER) >/dev/null 2>&1; then k3d image import $(SANDBOX_IMAGE) -c $(CLUSTER); fi

cluster-up: ## Start the local Kubernetes cluster (k3d; doesn't switch your kube context)
	k3d cluster create $(CLUSTER) --kubeconfig-switch-context=false --no-lb --k3s-arg "--disable=traefik@server:0" --wait
	$(MAKE) --no-print-directory sandbox-image

cluster-down: ## Delete the local Kubernetes cluster
	k3d cluster delete $(CLUSTER)

agent: ## Run the agent: make agent TASK="make the tests pass" [SEED=benchmarks/tasks/fix-calculator]
	uv run asf-agent --project $(PROJECT) $(if $(SEED),--seed $(SEED)) "$(TASK)"
