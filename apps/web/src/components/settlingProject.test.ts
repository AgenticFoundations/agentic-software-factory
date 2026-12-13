import { describe, expect, it } from "vitest";

import { refetchWhileSettling } from "@/components/settlingProject";
import { otherProject, project } from "@/test/fixtures";

describe("refetchWhileSettling", () => {
  it("polls while any project is in an in-progress state", () => {
    expect(
      refetchWhileSettling([project, { ...otherProject, state: "creating" }]),
    ).toBe(2000);
  });

  it("keeps polling a settled project until its problem clears", () => {
    const failing = {
      ...project,
      state_reason: "Sandbox service unavailable.",
    };
    expect(refetchWhileSettling([otherProject, failing])).toBe(2000);
    expect(refetchWhileSettling([{ ...failing, state_reason: null }])).toBe(
      false,
    );
  });

  it("stops once every project is settled or nothing is loaded", () => {
    expect(refetchWhileSettling([project, otherProject])).toBe(false);
    expect(refetchWhileSettling(undefined)).toBe(false);
  });
});
