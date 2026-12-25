import { screen } from "@testing-library/react";
import { http, HttpResponse } from "msw";
import { describe, expect, it } from "vitest";

import { project, runtimeUrl, serveProject } from "@/test/fixtures";
import { openPath } from "@/test/openPath";
import { server } from "@/test/server";

describe("a project that isn't running", () => {
  it.each(["board", "timeline"])(
    "asks its runtime nothing on the %s",
    async (tab) => {
      serveProject({ current: { ...project, state: "stopped" } });
      let wasAsked = false;
      server.use(
        http.get(`${runtimeUrl}/*`, () => {
          wasAsked = true;
          return HttpResponse.json({ items: [], next_cursor: null });
        }),
      );
      openPath(`/projects/${project.id}/${tab}`);
      expect(
        await screen.findByRole("heading", {
          name: "The project isn't running",
        }),
      ).toBeInTheDocument();
      expect(wasAsked).toBe(false);
    },
  );
});
