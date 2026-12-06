import { execFileSync } from "node:child_process";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";

import { generate } from "orval";
import { z } from "zod";

const operationsById = z.record(z.string(), z.looseObject({}));
const openApiDocument = z.looseObject({
  paths: z.record(z.string(), operationsById),
});

function exportControlPlaneOpenApi(): string {
  return execFileSync(
    path.resolve("../../.venv/bin/python"),
    [
      "-B",
      "-c",
      "import json; from asf_control_plane.main import create_app; print(json.dumps(create_app().openapi()))",
    ],
    {
      encoding: "utf8",
      env: { ...process.env, PYTHONPATH: path.resolve("../control_plane/src") },
    },
  );
}

const api = openApiDocument.parse(JSON.parse(exportControlPlaneOpenApi()));

// Only the operations the UI uses are generated, each under a stable client-side name.
const operations: Record<string, Record<string, string>> = {
  "/api/v1/projects": { get: "listProjects", post: "createProject" },
  "/api/v1/projects/{project_id}": { get: "getProject" },
  "/api/v1/projects/{project_id}/agents": { get: "listProjectAgents" },
};
api.paths = Object.fromEntries(
  Object.entries(operations).map(([route, methods]) => [
    route,
    Object.fromEntries(
      Object.entries(methods).map(([method, name]) => {
        const operation = api.paths[route]?.[method];
        if (!operation) {
          throw new Error(`Missing OpenAPI operation: ${method} ${route}`);
        }
        return [method, { ...operation, operationId: name }];
      }),
    ),
  ]),
);
const temporary = mkdtempSync(path.join(tmpdir(), "asf-web-openapi-"));
try {
  const target = path.join(temporary, "openapi.json");
  writeFileSync(target, JSON.stringify(api));
  await generate({
    input: target,
    output: {
      target: "./src/api/generated/control-plane.ts",
      client: "react-query",
      httpClient: "fetch",
      override: {
        mutator: { path: "./src/api/request.ts", name: "request" },
        operations: Object.fromEntries(
          ["listProjects", "listProjectAgents"].map((name) => [
            name,
            { query: { useInfinite: true, useInfiniteQueryParam: "cursor" } },
          ]),
        ),
        fetch: { includeHttpResponseReturnType: false },
      },
    },
  });
  await generate({
    input: { target, filters: { operationIds: ["createProject"] } },
    output: {
      target: "./src/api/generated/validation.ts",
      client: "zod",
      override: {
        zod: {
          generate: {
            response: false,
            query: false,
            param: false,
            header: false,
          },
        },
      },
    },
  });
} finally {
  rmSync(temporary, { recursive: true, force: true });
}
