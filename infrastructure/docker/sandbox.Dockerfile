# Sandbox image: where project commands run. No secrets, non-root, network is disabled at run time.
# POC: pytest is preinstalled because sandboxes can't install packages (no network).
# Build from the repo root: make sandbox-image

FROM python:3.14-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.13.6 /uv /bin/uv
COPY packages/tool_registry /src/tool_registry
COPY services/sandbox_runtime /src/sandbox_runtime
# The helper gets its own venv so it never mixes with the project's Python packages.
RUN uv venv /opt/asf && uv pip install --no-sources --python /opt/asf/bin/python /src/tool_registry /src/sandbox_runtime

FROM python:3.14-slim
RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir pytest \
    && useradd --create-home --uid 1000 sandbox \
    && mkdir /workspace && chown sandbox:sandbox /workspace
COPY --from=build /opt/asf /opt/asf
USER sandbox
WORKDIR /workspace
ENV ASF_WORKSPACE=/workspace
CMD ["sleep", "infinity"]
