# Where agents' commands run. SWE-ReX's server, from the workspace lock, lives in its own
# environment under /opt/asf, so nothing the project installs touches it; the read-only root
# filesystem keeps commands from changing it.
FROM python:3.14.10-slim AS python
COPY --from=ghcr.io/astral-sh/uv:0.13.6 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=0 UV_PROJECT_ENVIRONMENT=/opt/asf
WORKDIR /app
# uv resolves the whole workspace from the lock, so every member's pyproject.toml must be present.
COPY pyproject.toml uv.lock ./
COPY apps/control_plane/pyproject.toml apps/control_plane/
COPY apps/project_runtime/pyproject.toml apps/project_runtime/
COPY apps/sandbox_runtime/pyproject.toml apps/sandbox_runtime/
COPY packages/contracts/pyproject.toml packages/contracts/
COPY packages/model_client/pyproject.toml packages/model_client/
RUN uv sync --frozen --no-dev --no-install-workspace --package asf-sandbox-runtime

FROM python:3.14.10-slim
RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/* \
    && mkdir /workspace && chown 10001:10001 /workspace
COPY --from=python /opt/asf /opt/asf
# Numeric, so Kubernetes can verify runAsNonRoot without resolving a user name.
USER 10001:10001
WORKDIR /workspace
EXPOSE 8000
# Refuses to start without a token: without one the server would run any caller's commands.
CMD ["/bin/sh", "-c", "exec /opt/asf/bin/swerex-remote --host 0.0.0.0 --port 8000 --auth-token \"${ASF_SANDBOX_TOKEN:?ASF_SANDBOX_TOKEN must be set}\""]
