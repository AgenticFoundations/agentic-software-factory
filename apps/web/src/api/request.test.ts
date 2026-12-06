import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import { ApiError, request } from "@/api/request";
import { server } from "@/test/server";

const PROJECTS_URL = "/api/v1/projects";

describe("request", () => {
  it("returns the successful response body", async () => {
    server.use(http.get(PROJECTS_URL, () => HttpResponse.json({ items: [] })));

    await expect(request(PROJECTS_URL)).resolves.toStrictEqual({ items: [] });
  });

  it("returns undefined for a response without a body", async () => {
    server.use(
      http.delete(PROJECTS_URL, () => new HttpResponse(null, { status: 204 })),
    );

    await expect(
      request(PROJECTS_URL, { method: "DELETE" }),
    ).resolves.toBeUndefined();
  });

  it.each([
    {
      name: "problem document with detail",
      response: () =>
        HttpResponse.json({ detail: "Project not found." }, { status: 404 }),
      status: 404,
      message: "Project not found.",
    },
    {
      name: "problem document with only a title",
      response: () =>
        HttpResponse.json({ title: "Not Found" }, { status: 404 }),
      status: 404,
      message: "Not Found",
    },
    {
      name: "non-JSON body",
      response: () => new HttpResponse("Gateway failure", { status: 502 }),
      status: 502,
      message: "Request failed (HTTP 502).",
    },
  ])(
    "rejects with ApiError and the HTTP status for a $name",
    async ({ response, status, message }) => {
      server.use(http.get(PROJECTS_URL, response));

      const pending = request(PROJECTS_URL);

      await expect(pending).rejects.toBeInstanceOf(ApiError);
      await expect(pending).rejects.toMatchObject({ status, message });
    },
  );

  it("keeps the problem document, such as validation errors, on the ApiError", async () => {
    const problem = {
      detail: "Request validation failed",
      errors: [{ loc: ["body", "name"] }],
    };
    server.use(
      http.post(PROJECTS_URL, () =>
        HttpResponse.json(problem, { status: 422 }),
      ),
    );

    await expect(
      request(PROJECTS_URL, { method: "POST" }),
    ).rejects.toMatchObject({ problem });
  });
});
