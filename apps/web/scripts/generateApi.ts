import { execFileSync } from "node:child_process";
import { existsSync, mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";

import { generate } from "orval";

const webDirectory = path.resolve(import.meta.dirname, "..");
const python = path.resolve(webDirectory, "../../.venv/bin/python");
const EXPORT_OPENAPI =
  "import json, sys; from asf_control_plane.main import create_app; " +
  "open(sys.argv[1], 'w').write(json.dumps(create_app().openapi()))";

function exportControlPlaneOpenApi(openApiFile: string): void {
  if (!existsSync(python)) {
    throw new Error(
      `No Python environment at ${python}; run \`make install\` first.`,
    );
  }
  execFileSync(python, ["-B", "-c", EXPORT_OPENAPI, openApiFile], {
    stdio: "inherit",
  });
}

const temporaryDirectory = mkdtempSync(path.join(tmpdir(), "asf-web-openapi-"));
try {
  const openApiFile = path.join(temporaryDirectory, "openapi.json");
  exportControlPlaneOpenApi(openApiFile);
  await generate(
    {
      input: openApiFile,
      output: {
        target: path.join(webDirectory, "src/api/generated/controlPlane.ts"),
        client: "react-query",
        httpClient: "fetch",
        override: {
          mutator: {
            path: path.join(webDirectory, "src/api/request.ts"),
            name: "request",
          },
          fetch: { includeHttpResponseReturnType: false },
          query: { useSuspenseQuery: true },
          operations: {
            list_projects: {
              query: { useInfinite: true, useInfiniteQueryParam: "cursor" },
            },
          },
        },
      },
    },
    webDirectory,
    { throwOnError: true },
  );
  // Request validation schemas, so forms check the API's own constraints instead of a hand-kept copy.
  await generate(
    {
      input: openApiFile,
      output: {
        target: path.join(
          webDirectory,
          "src/api/generated/controlPlane.zod.ts",
        ),
        client: "zod",
        override: {
          zod: {
            generate: {
              param: false,
              query: false,
              header: false,
              body: true,
              response: false,
            },
          },
        },
      },
    },
    webDirectory,
    { throwOnError: true },
  );
} finally {
  rmSync(temporaryDirectory, { recursive: true, force: true });
}
