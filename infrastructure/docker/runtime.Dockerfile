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
RUN uv sync --frozen --no-dev --no-install-workspace --package asf-project-runtime
COPY packages/contracts/src packages/contracts/src
COPY packages/model_client/src packages/model_client/src
COPY apps/project_runtime/src apps/project_runtime/src
RUN uv sync --frozen --no-dev --no-editable --package asf-project-runtime

# The Beads CLI the agents keep their issue graph in; pinned, with the release's own checksums.
FROM python:3.14.10-slim AS bd
ARG BD_VERSION=1.4.0
RUN set -eux; \
    apt-get update; \
    apt-get install -y --no-install-recommends ca-certificates curl; \
    rm -rf /var/lib/apt/lists/*; \
    arch=$(uname -m); \
    case "$arch" in \
        x86_64) arch=amd64 ;; \
        aarch64|arm64) arch=arm64 ;; \
        *) exit 1 ;; \
    esac; \
    asset="beads_${BD_VERSION}_linux_${arch}.tar.gz"; \
    base="https://github.com/gastownhall/beads/releases/download/v${BD_VERSION}"; \
    curl -fsSL -o "/tmp/${asset}" "${base}/${asset}"; \
    curl -fsSL -o /tmp/checksums.txt "${base}/checksums.txt"; \
    line=$(grep "  ${asset}$" /tmp/checksums.txt); \
    cd /tmp; \
    printf '%s\n' "$line" | sha256sum -c -; \
    mkdir /tmp/bd-extract; \
    tar -xzf "/tmp/${asset}" -C /tmp/bd-extract; \
    install -m 0755 /tmp/bd-extract/bd /usr/local/bin/bd

FROM python:3.14.10-slim
WORKDIR /app
COPY --from=python /app/.venv .venv
COPY --from=bd /usr/local/bin/bd /usr/local/bin/bd
COPY config/asf.yaml config/asf.yaml
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1
# Numeric, so Kubernetes can verify runAsNonRoot without resolving a user name.
USER 10001:10001
EXPOSE 8000
CMD ["uvicorn", "asf_project_runtime.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
