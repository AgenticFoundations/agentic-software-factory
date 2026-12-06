# ASF web

The web UI: React, built with Vite, routed with TanStack Router. In development Vite serves it on port 5173 and proxies `/api` to the control plane on port 8000. In production the control plane serves the built files from `dist/`.

Requires Node 24+ and pnpm (version pinned in `package.json`). From the repository root, `make install`, `make dev`, `make check`, `make fix` and `make build` cover the web UI alongside the Python code. Inside this folder:

| Command             | What it does                                                                                                 |
| ------------------- | ------------------------------------------------------------------------------------------------------------ |
| `pnpm dev`          | Start the dev server alone                                                                                   |
| `pnpm check`        | Types, lint, format, dead code, duplication, audit, tests with coverage, build                               |
| `pnpm fix`          | Autofix lint issues and format                                                                               |
| `pnpm generate:api` | Regenerate the typed client and Zod schemas from the control plane's OpenAPI document (needs `make install`) |

After changing the control plane API, run `pnpm generate:api` (or `make check`, which runs it) and commit `src/api/generated`; `make check` fails while the committed client is out of date.

Coding and styling rules: [AGENTS.md](AGENTS.md). The palette lives in `src/theme.ts`.
