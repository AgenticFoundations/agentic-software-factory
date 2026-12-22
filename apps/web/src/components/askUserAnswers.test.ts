import { describe, expect, it } from "vitest";

import type { Question } from "@/api/generated/runtime";
import {
  answerOf,
  emptyDrafts,
  isAnswered,
  NOT_ANSWERED,
  toResponse,
} from "@/components/askUserAnswers";

const questions: Question[] = [
  {
    header: "Users",
    question: "Who uses it?",
    options: [{ label: "Bakers" }, { label: "Shoppers" }],
    multi_select: true,
  },
  {
    header: "Style",
    question: "What style?",
    options: [{ label: "Warm" }, { label: "Minimal" }],
  },
];

describe("ask user answers", () => {
  it("answers with the picked labels, or the user's own words instead", () => {
    expect(
      toResponse(questions, {
        q0: { picked: ["Bakers", "Shoppers"], own: "" },
        q1: { picked: ["Warm"], own: "  Something cosy  " },
      }),
    ).toStrictEqual({
      answers: [
        { header: "Users", selected: ["Bakers", "Shoppers"] },
        { header: "Style", custom_answer: "Something cosy" },
      ],
    });
  });

  it("counts a question answered once it has a pick or non-blank words", () => {
    const drafts = emptyDrafts(questions);
    expect(Object.values(drafts).map((draft) => isAnswered(draft))).toEqual([
      false,
      false,
    ]);
    expect(isAnswered({ picked: [], own: " ".repeat(3) })).toBe(false);
    expect(isAnswered({ picked: ["Minimal"], own: "" })).toBe(true);
    expect(isAnswered({ picked: [], own: "Mine" })).toBe(true);
  });

  it.each([
    {
      name: "the response sent from this page",
      result: {
        answers: [{ header: "Users", selected: ["Bakers", "Shoppers"] }],
      },
      expected: "Bakers, Shoppers",
    },
    {
      name: "the user's own words",
      result: { answers: [{ header: "Users", custom_answer: "Everyone" }] },
      expected: "Everyone",
    },
    {
      name: "the runtime's rendering, as a reloaded chat carries it",
      result: JSON.stringify({ Users: ["Shoppers"] }),
      expected: "Shoppers",
    },
    {
      name: "a declined question",
      result: { answers: [], cancelled: true },
      expected: NOT_ANSWERED,
    },
    {
      name: "the runtime's decline text",
      result:
        "The user declined to answer. Continue without the answer, or ask differently if it is essential.",
      expected: NOT_ANSWERED,
    },
    {
      name: "a question the user answered by writing instead",
      result:
        "The user didn't pick an option and wrote the message that follows instead; it may answer this question in their own words.",
      expected: NOT_ANSWERED,
    },
    {
      name: "the cancelled result assistant-ui writes when the user types instead",
      result: { error: "Tool call cancelled by user" },
      expected: NOT_ANSWERED,
    },
  ])("shows $name", ({ result, expected }) => {
    expect(answerOf(result, "Users")).toBe(expected);
  });
});
