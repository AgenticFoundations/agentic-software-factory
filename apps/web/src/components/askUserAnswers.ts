import { z } from "zod";

import type { Question } from "@/api/generated/runtime";
import { AskUserResponse } from "@/api/generated/runtime.zod";

export interface Draft {
  readonly picked: string[];
  readonly own: string;
}
export type Drafts = Record<string, Draft>;

export const NOT_ANSWERED = "Not answered";

// The runtime's rendering of the answers, which a reloaded chat carries.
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
      return own === ""
        ? { header: question.header, selected: draft.picked }
        : { header: question.header, custom_answer: own };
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
  // First: the response format fills in defaults, so the rendering would pass as an empty response.
  const fromRuntime = rendered.safeParse(value);
  if (fromRuntime.success) {
    return fromRuntime.data[header]?.join(", ") ?? NOT_ANSWERED;
  }
  const fromPage = AskUserResponse.safeParse(value);
  if (!fromPage.success) return NOT_ANSWERED;
  const answer = fromPage.data.answers.find((a) => a.header === header);
  return answer?.custom_answer ?? answer?.selected.join(", ") ?? NOT_ANSWERED;
}
