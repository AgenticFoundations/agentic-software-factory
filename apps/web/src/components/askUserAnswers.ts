import { z } from "zod";

import type { AskUserResponse, Question } from "@/api/generated/runtime";

// Picks are option indices, so a label never has to survive as a form value.
export interface Draft {
  readonly picked: string[];
  readonly own: string;
}
export type Drafts = Record<string, Draft>;

export const NOT_ANSWERED = "Not answered";

const sentAnswer = z.object({
  header: z.string(),
  selected: z.array(z.string()).optional(),
  custom_answer: z.string().nullish(),
});
// What the user sent from this page.
const sent = z.object({ answers: z.array(sentAnswer) });
// The runtime's rendering of it, which a reloaded chat carries.
const rendered = z.record(z.string(), z.array(z.string()));

export function draftKey(index: number): string {
  return `q${String(index)}`;
}

export function emptyDrafts(questions: readonly Question[]): Drafts {
  return Object.fromEntries(
    Array.from(questions.keys(), (index) => [draftKey(index), emptyDraft()]),
  );
}

function emptyDraft(): Draft {
  return { picked: [], own: "" };
}

export function isAnswered(draft: Partial<Draft> | undefined): boolean {
  return (draft?.own ?? "").trim() !== "" || (draft?.picked?.length ?? 0) > 0;
}

export function toResponse(
  questions: readonly Question[],
  drafts: Drafts,
): AskUserResponse {
  return {
    answers: questions.map((question, index) => {
      const draft = drafts[draftKey(index)] ?? emptyDraft();
      const own = draft.own.trim();
      if (own !== "") return { header: question.header, custom_answer: own };
      return {
        header: question.header,
        selected: draft.picked.map(
          (pick) => question.options[Number(pick)]?.label ?? pick,
        ),
      };
    }),
  };
}

function parsed(result: unknown): unknown {
  if (typeof result !== "string") return result;
  try {
    return JSON.parse(result) as unknown;
  } catch {
    return result;
  }
}

export function answerOf(result: unknown, header: string): string {
  const value = parsed(result);
  const fromPage = sent.safeParse(value);
  if (fromPage.success) {
    const answer = fromPage.data.answers.find((a) => a.header === header);
    return (
      answer?.custom_answer ?? answer?.selected?.join(", ") ?? NOT_ANSWERED
    );
  }
  const fromRuntime = rendered.safeParse(value);
  return fromRuntime.success
    ? (fromRuntime.data[header]?.join(", ") ?? NOT_ANSWERED)
    : NOT_ANSWERED;
}
