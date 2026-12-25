import { execFileSync } from "node:child_process";
import {
  existsSync,
  mkdtempSync,
  readFileSync,
  rmSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";

import { generate } from "orval";

const webDirectory = path.resolve(import.meta.dirname, "..");
const python = path.resolve(webDirectory, "../../.venv/bin/python");
const exportOpenApi = (module: string): string =>
  `import json, sys; from ${module}.main import create_app; ` +
  "open(sys.argv[1], 'w').write(json.dumps(create_app().openapi()))";

const RUNTIME_PREFIX = "/public/";
const FORWARD_PREFIX = "/api/v1/projects/{project_id}/runtime/";
const PROJECT_ID = {
  name: "project_id",
  in: "path",
  required: true,
  description: "Id of the project whose runtime answers.",
  schema: { type: "string", format: "uuid" },
};

interface Operation {
  parameters?: unknown[];
  responses?: Record<string, { content?: Record<string, object> }>;
}

function writeOpenApi(module: string, openApiFile: string): void {
  if (!existsSync(python)) {
    throw new Error(
      `No Python environment at ${python}; run \`make install\` first.`,
    );
  }
  execFileSync(python, ["-B", "-c", exportOpenApi(module), openApiFile], {
    stdio: "inherit",
  });
}

// FastAPI emits 3.2's `itemSchema` (each server-sent event's schema) in its 3.1 document, which
// Orval's validator rejects.
function withoutItemSchemas(
  responses: Operation["responses"],
): Operation["responses"] {
  return (
    responses &&
    Object.fromEntries(
      Object.entries(responses).map(([status, response]) => [
        status,
        {
          ...response,
          ...(response.content && {
            content: Object.fromEntries(
              Object.entries(response.content).map(([type, media]) => [
                type,
                Object.fromEntries(
                  Object.entries(media).filter(([key]) => key !== "itemSchema"),
                ),
              ]),
            ),
          }),
        },
      ]),
    )
  );
}

interface RuntimeOpenApi {
  paths: Record<string, Record<string, Operation>>;
  components: {
    schemas: Record<
      string,
      { "x-interaction"?: { tool: string; part?: string } }
    >;
  };
}

// The tool each interaction is asked with, keyed by its request schema's name.
function writeInteractionTools(openApiFile: string): void {
  const spec = JSON.parse(readFileSync(openApiFile, "utf8")) as RuntimeOpenApi;
  const tools = Object.fromEntries(
    Object.entries(spec.components.schemas).flatMap(([name, schema]) => {
      const interaction = schema["x-interaction"];
      return interaction?.part === "request" ? [[name, interaction.tool]] : [];
    }),
  );
  writeFileSync(
    path.join(webDirectory, "src/api/generated/interactions.ts"),
    "// Generated from the runtime's OpenAPI document; do not edit.\n\n" +
      `export const INTERACTION_TOOLS = ${JSON.stringify(tools, null, 2)} as const;\n`,
  );
}

// The UI reaches a runtime only through the control plane's forward, which reaches its public
// routes alone, so only those are kept, at the paths the forward serves them on.
function forwardRuntimePaths(openApiFile: string): void {
  const spec = JSON.parse(readFileSync(openApiFile, "utf8")) as RuntimeOpenApi;
  spec.paths = Object.fromEntries(
    Object.entries(spec.paths)
      .filter(([route]) => route.startsWith(RUNTIME_PREFIX))
      .map(([route, operations]) => {
        const forwarded = Object.fromEntries(
          Object.entries(operations).map(([method, operation]) => [
            method,
            {
              ...operation,
              parameters: [PROJECT_ID, ...(operation.parameters ?? [])],
              responses: withoutItemSchemas(operation.responses),
            },
          ]),
        );
        return [FORWARD_PREFIX + route.slice(RUNTIME_PREFIX.length), forwarded];
      }),
  );
  writeFileSync(openApiFile, JSON.stringify(spec));
}

async function generateClient(
  openApiFile: string,
  name: string,
  operations: Record<string, object> = {},
): Promise<void> {
  await generate(
    {
      input: openApiFile,
      output: {
        target: path.join(webDirectory, `src/api/generated/${name}.ts`),
        client: "react-query",
        httpClient: "fetch",
        override: {
          mutator: {
            path: path.join(webDirectory, "src/api/request.ts"),
            name: "request",
          },
          fetch: { includeHttpResponseReturnType: false },
          query: { useSuspenseQuery: true },
          operations,
        },
      },
    },
    webDirectory,
    { throwOnError: true },
  );
}

const temporaryDirectory = mkdtempSync(path.join(tmpdir(), "asf-web-openapi-"));
try {
  const controlPlane = path.join(temporaryDirectory, "controlPlane.json");
  writeOpenApi("asf_control_plane", controlPlane);
  await generateClient(controlPlane, "controlPlane", {
    list_projects: {
      query: { useInfinite: true, useInfiniteQueryParam: "cursor" },
    },
  });
  // Request validation schemas, so forms check the API's own constraints instead of a hand-kept copy.
  await generate(
    {
      input: controlPlane,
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
  const runtime = path.join(temporaryDirectory, "runtime.json");
  writeOpenApi("asf_project_runtime", runtime);
  writeInteractionTools(runtime);
  forwardRuntimePaths(runtime);
  await generateClient(runtime, "runtime", {
    list_events: {
      query: { useInfinite: true, useInfiniteQueryParam: "cursor" },
    },
  });
  // Every component schema, including the interactions' formats, which no route takes or returns.
  await generate(
    {
      input: runtime,
      output: {
        client: "zod",
        schemas: {
          type: "zod",
          path: path.join(webDirectory, "src/api/generated/runtime.zod.ts"),
          mode: "single",
        },
      },
    },
    webDirectory,
    { throwOnError: true },
  );
} finally {
  rmSync(temporaryDirectory, { recursive: true, force: true });
}
