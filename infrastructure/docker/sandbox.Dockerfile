# The image the sandbox service starts a project's sandboxes from: the tools the agents work
# with, plus the OpenSandbox execd that runs their commands.
FROM opensandbox/execd:release-1.3.1 AS execd
# The node the agents' tooling runs on, from the official image.
FROM node:24.14.0-slim AS node

FROM python:3.14.10-slim

# The service stages execd into sandboxes itself; this baking follows the layout its own
# Kubernetes templates install, so the image also works wherever nothing stages it.
COPY --from=execd /execd /opt/opensandbox/execd
COPY --from=execd /bootstrap.sh /opt/opensandbox/bootstrap.sh
COPY --from=node /usr/local/bin/node /usr/local/bin/
COPY --from=node /usr/local/lib/node_modules /usr/local/lib/node_modules
COPY --from=ghcr.io/astral-sh/uv:0.13.6 /uv /usr/local/bin/uv

RUN set -eux; \
    chmod 0755 /opt/opensandbox/execd /opt/opensandbox/bootstrap.sh; \
    ln -s ../lib/node_modules/corepack/dist/corepack.js /usr/local/bin/corepack; \
    ln -s ../lib/node_modules/npm/bin/npm-cli.js /usr/local/bin/npm; \
    ln -s ../lib/node_modules/npm/bin/npx-cli.js /usr/local/bin/npx; \
    apt-get update; \
    apt-get install -y --no-install-recommends ca-certificates curl git; \
    rm -rf /var/lib/apt/lists/*; \
    corepack enable; \
    corepack prepare pnpm@12.25.1 --activate; \
    pip install --no-cache-dir strictdoc==0.33.1
