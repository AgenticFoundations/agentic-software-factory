import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import { beforeEach, describe, expect, it } from "vitest";

import { openPath } from "@/test/openPath";
import { server } from "@/test/server";

describe("routes", () => {
  beforeEach(() => {
    server.use(
      http.get("/api/v1/projects", () =>
        HttpResponse.json({ items: [], next_cursor: null }),
      ),
    );
  });
  it("keeps the development portal directly reachable", async () => {
    const testRouter = openPath("/projects");

    expect(
      await screen.findByRole("heading", { level: 1, name: "Projects" }),
    ).toBeInTheDocument();
    expect(testRouter.state.location.pathname).toBe("/projects");
    expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
  });

  it.each([
    {
      path: "/",
      trigger: "Log in",
      title: "A workspace for your AI engineering team",
    },
    { path: "/projects", trigger: "Account", title: "Projects" },
  ])(
    "explains login availability at $path",
    async ({ path, trigger, title }) => {
      const user = userEvent.setup();
      const testRouter = openPath(path);
      expect(
        await screen.findByRole("heading", { level: 1, name: title }),
      ).toBeInTheDocument();
      await user.click(screen.getByRole("button", { name: trigger }));
      expect(
        await screen.findByRole("dialog", { name: "Account" }),
      ).toHaveTextContent("Login is not implemented yet.");
      await user.keyboard("{Escape}");
      expect(testRouter.state.location.pathname).toBe(path);
    },
  );

  it.each(["/missing", "/projects/missing/agents"])(
    "shows the 404 page for %s inside the app shell and offers a route home",
    async (path) => {
      const user = userEvent.setup();
      const testRouter = openPath(path);

      expect(
        await screen.findByRole("heading", {
          level: 1,
          name: "Page not found",
        }),
      ).toBeInTheDocument();
      expect(testRouter.state.location.pathname).toBe(path);
      expect(screen.getAllByRole("heading", { level: 1 })).toHaveLength(1);
      expect(screen.getByRole("banner")).toBeInTheDocument();
      expect(
        screen.getByRole("button", { name: /^Switch to (dark|light) mode$/ }),
      ).toBeInTheDocument();

      const homeLink = screen.getByRole("link", { name: "Back to home" });
      expect(homeLink).toHaveAttribute("href", "/");
      await user.click(homeLink);

      expect(
        await screen.findByRole("heading", {
          level: 1,
          name: "A workspace for your AI engineering team",
        }),
      ).toBeInTheDocument();
      expect(testRouter.state.location.pathname).toBe("/");
    },
  );
});
