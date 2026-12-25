import type { ProjectEvent } from "@/api/generated/runtime";

const TEXT_FIELDS = ["question", "answer", "reason", "summary"] as const;

function sentenceCase(words: string): string {
  return words.charAt(0).toUpperCase() + words.slice(1);
}

function who(name: string): string | undefined {
  if (name === "supervisor") return undefined;
  return name === "user" ? "You" : name;
}

// Types read `<who>.<subject>.<what happened>`, so their last two parts say what happened, and a
// new type reads well without a change here.
export function describeEvent(event: ProjectEvent): {
  line: string;
  detail?: string;
} {
  const [, subject = "", happened = ""] = event.type.split(".", 3);
  let title = sentenceCase(`${subject} ${happened}`.replaceAll("_", " "));
  let detail = TEXT_FIELDS.map((field) => event.payload[field]).find(
    (text): text is string => typeof text === "string",
  );
  // A one-word text is a kind, such as how requirements were finalized; anything longer is a detail.
  if (detail !== undefined && !/\s/u.test(detail)) {
    title += ` (${detail})`;
    detail = undefined;
  }
  const from = who(event.emitted_by);
  const to =
    event.handler === null || event.handler === event.emitted_by
      ? undefined
      : who(event.handler);
  let line = title;
  if (from !== undefined)
    line = to === undefined ? `${from}: ${title}` : `${from} → ${to}: ${title}`;
  return detail === undefined ? { line } : { line, detail };
}
