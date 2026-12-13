import { describe, expect, it } from "vitest";

import { projectRefetchInterval } from "@/components/projectRefetchInterval";
import { otherProject, project } from "@/test/fixtures";

describe("projectRefetchInterval", () => {
  it("polls while any project is in an in-progress state", () => {
    expect(
      projectRefetchInterval([project, { ...otherProject, state: "creating" }]),
    ).toBe(2000);
  });

  it("slows down during recovery unless another project is transitioning", () => {
    const failing = {
      ...project,
      state_reason: "Sandbox service unavailable.",
    };
    expect(projectRefetchInterval([otherProject, failing])).toBe(30_000);
    expect(
      projectRefetchInterval([failing, { ...otherProject, state: "starting" }]),
    ).toBe(2000);
    expect(projectRefetchInterval([{ ...failing, state_reason: null }])).toBe(
      false,
    );
  });

  it("stops when all projects are settled and healthy or nothing is loaded", () => {
    expect(projectRefetchInterval([project, otherProject])).toBe(false);
    expect(projectRefetchInterval()).toBe(false);
  });
});
