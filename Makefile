MEMBERS = apps/control_plane packages/model_client packages/sandbox_client packages/evaluation services/sandbox_runtime packages/tool_registry packages/agent_harness
SKYLOS_RULES = SKY-U001,SKY-U002,SKY-U003,SKY-U004,SKY-Q302,SKY-Q306
# Approved vulnerabilities: add `--ignore-vuln <ID>` here with a comment saying why.
AUDIT_IGNORE =
SANDBOX_IMAGE = asf-sandbox:dev
CLUSTER = asf
PROJECT = demo
API = http://127.0.0.1:8000/api/v1
COMPOSE = docker compose -f infrastructure/compose/compose.yaml --env-file .env

.DEFAULT_GOAL := help
.PHONY: dev secrets audit scan dup imports deps help install fix format lint typecheck test check build clean dc-up dc-down dc-logs dc-ps dc-build sandbox-image cluster-up cluster-down project-up project-down agent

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

secrets: ## Scan for leaked secrets: git history (Skylos) and tracked files (detect-secrets)
	uv run skylos secrets-history . --strict
	git ls-files -z ':!.secrets.baseline' ':!uv.lock' | xargs -0 uv run detect-secrets-hook --baseline .secrets.baseline

audit: ## Check locked dependencies for known vulnerabilities (pip-audit)
	uv export --frozen --no-emit-workspace --quiet | uv run pip-audit --disable-pip -r /dev/stdin $(AUDIT_IGNORE)

scan: ## Dead code, nesting and cognitive complexity (Skylos)
	uv run skylos apps packages services --quality --select $(SKYLOS_RULES) --format concise --no-upload

dup: ## Find duplicated code and import cycles (pylint)
	uv run pylint apps packages services

imports: ## Check architecture boundaries (import-linter)
	uv run lint-imports

deps: ## Find unused or undeclared dependencies (deptry)
	@for d in $(MEMBERS); do echo "deptry $$d"; (cd $$d && uv run deptry src) || exit 1; done

check: ## Run everything CI runs
	uv run ruff check .
	uv run ruff format --check .
	uv run pyright
	$(MAKE) --no-print-directory secrets
	$(MAKE) --no-print-directory scan
	$(MAKE) --no-print-directory dup
	$(MAKE) --no-print-directory imports
	$(MAKE) --no-print-directory deps
	$(MAKE) --no-print-directory audit
	uv run pytest

dev: ## Run the control plane with hot reload (http://127.0.0.1:8000/docs)
	uv run uvicorn asf_control_plane.main:create_app --factory --reload --host 127.0.0.1 --port 8000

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

sandbox-image: ## Build the sandbox image (and load it into k3d if the cluster runs)
	docker build -f infrastructure/docker/sandbox.Dockerfile -t $(SANDBOX_IMAGE) .
	@if k3d cluster get $(CLUSTER) >/dev/null 2>&1; then k3d image import $(SANDBOX_IMAGE) -c $(CLUSTER); fi

cluster-up: ## Start the local Kubernetes cluster (k3d; doesn't switch your kube context)
	k3d cluster create $(CLUSTER) --kubeconfig-switch-context=false --no-lb --k3s-arg "--disable=traefik@server:0" --wait
	$(MAKE) --no-print-directory sandbox-image

cluster-down: ## Delete the local Kubernetes cluster
	k3d cluster delete $(CLUSTER)

project-up: ## Create a project + sandbox via the control plane (needs `make dev`): make project-up PROJECT=demo
	curl -fsS -X POST $(API)/projects -H 'content-type: application/json' -d '{"project_id": "$(PROJECT)"}'; echo
	curl -fsS -X POST $(API)/projects/$(PROJECT)/sandboxes; echo

project-down: ## Delete a project and its files via the control plane: make project-down PROJECT=demo
	curl -fsS -X DELETE $(API)/projects/$(PROJECT)

agent: ## Run the agent: make agent TASK="make the tests pass" [SEED=benchmarks/tasks/fix-calculator]
	uv run asf-agent --project $(PROJECT) $(if $(SEED),--seed $(SEED)) "$(TASK)"
