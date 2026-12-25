import { describe, expect, it } from "vitest";

import type { ProjectEvent } from "@/api/generated/runtime";
import { eventDetail, eventLine } from "@/components/eventWords";

function event(overrides: Partial<ProjectEvent>): ProjectEvent {
  return {
    id: 1,
    type: "developer.task.ready_for_review",
    emitted_by: "developer-1",
    handler: "architect-1",
    task: null,
    payload: {},
    created_at: "2026-12-24T09:30:00Z",
    ...overrides,
  };
}

describe("event words", () => {
  it.each([
    {
      name: "names who hands work to whom",
      given: event({}),
      line: "developer-1 → architect-1: Task ready for review",
    },
    {
      name: "says the kind a one-word text names",
      given: event({
        type: "pm.requirements.finalized",
        emitted_by: "supervisor",
        handler: "architect-1",
        payload: { reason: "timeout" },
      }),
      line: "Requirements finalized (timeout)",
    },
    {
      name: "leaves out a record's missing handler",
      given: event({
        type: "manager.task.created",
        emitted_by: "manager-1",
        handler: null,
      }),
      line: "manager-1: Task created",
    },
    {
      name: "calls the user you",
      given: event({
        type: "user.project.stop_requested",
        emitted_by: "user",
        handler: "supervisor",
      }),
      line: "You: Project stop requested",
    },
  ])("$name", ({ given, line }) => {
    expect(eventLine(given)).toBe(line);
  });

  it("keeps a longer text as the detail", () => {
    const raised = event({
      type: "any.escalation.raised",
      payload: {
        to: "architect",
        question: "Which database should bookings use?",
      },
    });
    expect(eventLine(raised)).toBe(
      "developer-1 → architect-1: Escalation raised",
    );
    expect(eventDetail(raised)).toBe("Which database should bookings use?");
  });
});
