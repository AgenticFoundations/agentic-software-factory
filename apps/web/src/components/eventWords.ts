import type { ProjectEvent } from "@/api/generated/runtime";

const TEXT_FIELDS = ["question", "answer", "reason", "summary"] as const;

function sentenceCase(words: string): string {
  return words.charAt(0).toUpperCase() + words.slice(1);
}

function who(name: string): string | undefined {
  if (name === "supervisor") return undefined;
  return name === "user" ? "You" : name;
}

function textOf(event: ProjectEvent): string | undefined {
  const texts = TEXT_FIELDS.map((field) => event.payload[field]);
  return texts.find((text): text is string => typeof text === "string");
}

// Types read `<who>.<subject>.<what happened>`, so their last two parts say what happened, and a
// new type reads well without a change here.
function eventTitle(event: ProjectEvent): string {
  const [, subject = "", happened = ""] = event.type.split(".", 3);
  const title = sentenceCase(`${subject} ${happened}`.replaceAll("_", " "));
  const text = textOf(event);
  // A one-word text is a kind, such as how requirements were finalized; anything longer is a detail.
  return text === undefined || /\s/u.test(text) ? title : `${title} (${text})`;
}

export function eventLine(event: ProjectEvent): string {
  const from = who(event.emitted_by);
  const to =
    event.handler === null || event.handler === event.emitted_by
      ? undefined
      : who(event.handler);
  const title = eventTitle(event);
  if (from === undefined) return title;
  return to === undefined ? `${from}: ${title}` : `${from} → ${to}: ${title}`;
}

export function eventDetail(event: ProjectEvent): string | undefined {
  const text = textOf(event);
  return text !== undefined && /\s/u.test(text) ? text : undefined;
}
