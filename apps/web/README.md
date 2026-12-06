# ASF web

The web UI: React, built with Vite, routed with TanStack Router. In development Vite serves it on port 5173 and proxies `/api` to the control plane on port 8000. In production the control plane serves the built files from `dist/`.

Requires Node 24+ and pnpm (version pinned in `package.json`). The root `make` targets (`install`, `dev`, `check`, `fix`, `build`) cover the web UI alongside the Python code; inside this folder, `pnpm dev`, `pnpm check`, `pnpm fix` and `pnpm preview` (serve the production build) work on their own.

`pnpm generate:api` regenerates the typed client in `src/api/generated` from the control plane's OpenAPI document; it needs the repository's Python environment (`make install`).

Coding and styling rules: [AGENTS.md](AGENTS.md).
