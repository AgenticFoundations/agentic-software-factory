import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import { ApiError, request } from "@/api/request";
import { server } from "@/test/server";

const URL = "/api/v1/projects";

describe("request", () => {
  it("returns the successful response body", async () => {
    server.use(http.get(URL, () => HttpResponse.json({ items: [] })));

    await expect(request(URL)).resolves.toStrictEqual({ items: [] });
  });

  it.each([
    {
      name: "problem document",
      response: () =>
        HttpResponse.json({ detail: "Project not found." }, { status: 404 }),
      status: 404,
      message: "Project not found.",
    },
    {
      name: "non-JSON body",
      response: () => new HttpResponse("Gateway failure", { status: 502 }),
      status: 502,
      message: "Request failed (HTTP 502).",
    },
  ])(
    "raises ApiError with the HTTP status for a $name",
    async ({ response, status, message }) => {
      server.use(http.get(URL, response));

      const failure = request(URL);

      await expect(failure).rejects.toBeInstanceOf(ApiError);
      await expect(failure).rejects.toMatchObject({ status, message });
    },
  );
});
