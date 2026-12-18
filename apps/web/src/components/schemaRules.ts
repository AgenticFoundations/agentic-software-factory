import type { z } from "zod";

// The API keeps surrounding whitespace, so forms trim before validating.
export function trimValue(value: unknown): unknown {
  return typeof value === "string" ? value.trim() : value;
}

export function tooBigMessage(issue: z.core.$ZodRawIssue): string {
  return `Use at most ${String(issue.maximum)} characters.`;
}
