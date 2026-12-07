import "@testing-library/jest-dom/vitest";

import { cleanup } from "@testing-library/react";
import { afterAll, afterEach, beforeAll } from "vitest";

import { server } from "@/test/server";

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
