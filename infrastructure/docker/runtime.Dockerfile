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
RUN uv sync --frozen --no-dev --no-install-workspace --package asf-project-runtime
COPY packages/contracts/src packages/contracts/src
COPY packages/model_client/src packages/model_client/src
COPY packages/http/src packages/http/src
COPY packages/logging/src packages/logging/src
COPY apps/project_runtime/src apps/project_runtime/src
RUN uv sync --frozen --no-dev --no-editable --package asf-project-runtime

# The Beads CLI the agents keep their work graph in, pinned by the checksum stored here: the
# release's own checksums.txt ships with the binary, so checking against it only catches
# corruption. Per architecture, because the image builds where it will run.
FROM scratch AS bd-amd64
ADD --checksum=sha256:aa15ed0645ad56ccccfb152d636c88877a3b8715c5c0c4a517da72dab0b81c5d \
    https://github.com/gastownhall/beads/releases/download/v1.4.0/beads_1.4.0_linux_amd64.tar.gz /bd.tar.gz

FROM scratch AS bd-arm64
ADD --checksum=sha256:aeeb3adf3bec5d6d85a682d6e45db42f674d0f874e4dd17b8cc75047dd233ad0 \
    https://github.com/gastownhall/beads/releases/download/v1.4.0/beads_1.4.0_linux_arm64.tar.gz /bd.tar.gz

FROM bd-${TARGETARCH} AS bd

FROM python:3.14.10-slim
WORKDIR /app
COPY --from=python /app/.venv .venv
RUN --mount=from=bd,target=/bd tar -xzf /bd/bd.tar.gz -C /usr/local/bin bd
COPY config/asf.yaml config/asf.yaml
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1
# Numeric, so Kubernetes can verify runAsNonRoot without resolving a user name.
USER 10001:10001
EXPOSE 8000
CMD ["uvicorn", "asf_project_runtime.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
