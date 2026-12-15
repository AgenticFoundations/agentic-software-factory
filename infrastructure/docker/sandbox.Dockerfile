# The image the sandbox service starts a project's sandboxes from: the tools the agents work
# with, plus the OpenSandbox execd that runs their commands.
FROM opensandbox/execd:release-1.3.1 AS execd

FROM python:3.12-slim

# The service stages execd into sandboxes itself; this baking follows the layout its own
# Kubernetes templates install, so the image also works wherever nothing stages it.
COPY --from=execd /execd /opt/opensandbox/execd
COPY --from=execd /bootstrap.sh /opt/opensandbox/bootstrap.sh
COPY --from=ghcr.io/astral-sh/uv:0.13.6 /uv /usr/local/bin/uv

RUN set -eux; \
    chmod 0755 /opt/opensandbox/execd /opt/opensandbox/bootstrap.sh; \
    apt-get update; \
    apt-get install -y --no-install-recommends ca-certificates curl git; \
    rm -rf /var/lib/apt/lists/*; \
    curl -fsSL -o /tmp/setup_nodesource.sh https://deb.nodesource.com/setup_24.x; \
    bash /tmp/setup_nodesource.sh; \
    rm -f /tmp/setup_nodesource.sh; \
    apt-get install -y --no-install-recommends nodejs; \
    npm install -g --prefix /usr/local pnpm@12.25.1; \
    rm -rf /var/lib/apt/lists/*; \
    pip install --no-cache-dir strictdoc==0.33.1