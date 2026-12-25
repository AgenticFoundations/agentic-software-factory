FROM node:24.23.0-alpine AS web
WORKDIR /app/apps/web
RUN corepack enable
COPY apps/web/package.json apps/web/pnpm-lock.yaml apps/web/pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile
COPY apps/web/ ./
RUN pnpm build

FROM python:3.14.10-slim AS python
COPY --from=ghcr.io/astral-sh/uv:0.13.6 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=0
WORKDIR /app
# uv resolves the whole workspace from the lock, so every member's pyproject.toml must be present.
COPY pyproject.toml uv.lock ./
COPY apps/control_plane/pyproject.toml apps/control_plane/
COPY apps/project_runtime/pyproject.toml apps/project_runtime/
COPY apps/sandbox_runtime/pyproject.toml apps/sandbox_runtime/
COPY packages/contracts/pyproject.toml packages/contracts/
COPY packages/model_client/pyproject.toml packages/model_client/
COPY packages/http/pyproject.toml packages/http/
COPY packages/logging/pyproject.toml packages/logging/
COPY packages/pagination/pyproject.toml packages/pagination/
RUN uv sync --frozen --no-dev --no-install-workspace --package asf-control-plane
COPY apps/control_plane/src apps/control_plane/src
COPY packages/contracts/src packages/contracts/src
COPY packages/model_client/src packages/model_client/src
COPY packages/http/src packages/http/src
COPY packages/logging/src packages/logging/src
COPY packages/pagination/src packages/pagination/src
RUN uv sync --frozen --no-dev --no-editable --package asf-control-plane

FROM python:3.14.10-slim
WORKDIR /app
COPY --from=python /app/.venv .venv
COPY config/asf.yaml config/
COPY apps/control_plane/alembic.ini apps/control_plane/
COPY apps/control_plane/migrations apps/control_plane/migrations
COPY --from=web /app/apps/web/dist apps/web/dist
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1
# Numeric, so Kubernetes can verify runAsNonRoot without resolving a user name.
USER 10001:10001
EXPOSE 8000
CMD ["uvicorn", "asf_control_plane.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
