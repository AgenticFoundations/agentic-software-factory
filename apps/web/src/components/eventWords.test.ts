import { describe, expect, it } from "vitest";

import { describeEvent } from "@/components/eventWords";
import { projectEvent } from "@/test/fixtures";

describe("event words", () => {
  it.each([
    {
      name: "names who hands work to whom",
      event: projectEvent(),
      line: "developer-1 → architect-1: Task ready for review",
    },
    {
      name: "says the kind a one-word text names",
      event: projectEvent({
        type: "pm.requirements.finalized",
        emitted_by: "supervisor",
        payload: { reason: "timeout" },
      }),
      line: "Requirements finalized (timeout)",
    },
    {
      name: "leaves out a record's missing handler",
      event: projectEvent({
        type: "manager.task.created",
        emitted_by: "manager-1",
        handler: null,
      }),
      line: "manager-1: Task created",
    },
    {
      name: "calls the user you",
      event: projectEvent({
        type: "user.project.halt_requested",
        emitted_by: "user",
        handler: "supervisor",
      }),
      line: "You: Project halt requested",
    },
  ])("$name", ({ event, line }) => {
    expect(describeEvent(event)).toStrictEqual({ line });
  });

  it("keeps a longer text as the detail", () => {
    const raised = projectEvent({
      type: "any.escalation.raised",
      payload: {
        to: "architect",
        question: "Which database should bookings use?",
      },
    });
    expect(describeEvent(raised)).toStrictEqual({
      line: "developer-1 → architect-1: Escalation raised",
      detail: "Which database should bookings use?",
    });
  });
});
