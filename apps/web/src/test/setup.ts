import "@testing-library/jest-dom/vitest";

import { cleanup } from "@testing-library/react";
import { afterAll, afterEach, beforeAll, beforeEach, vi } from "vitest";

import { server } from "@/test/server";

// jsdom lays nothing out, so there is never a size change to report; the chat's viewport needs the API.
class NoResizeObserver {
  observe = vi.fn();
  unobserve = vi.fn();
  disconnect = vi.fn();
}

const unhandledRequests: string[] = [];

beforeAll(() => {
  server.listen({
    onUnhandledFrame: ({ frame, defaults }) => {
      const { data } = frame;
      unhandledRequests.push(
        typeof data === "object" &&
          data !== null &&
          "request" in data &&
          data.request instanceof Request
          ? `${data.request.method} ${data.request.url}`
          : frame.protocol,
      );
      defaults.error();
    },
  });
});

beforeEach(() => {
  vi.stubGlobal("ResizeObserver", NoResizeObserver);
});

afterEach(() => {
  cleanup();
  server.resetHandlers();
  localStorage.clear();
  // Fail here as well: a hook can turn the rejected request into error state the test never sees.
  const unhandled = unhandledRequests.splice(0);
  if (unhandled.length > 0) {
    throw new Error(`Requests without an MSW handler: ${unhandled.join(", ")}`);
  }
});

afterAll(() => {
  server.close();
});
