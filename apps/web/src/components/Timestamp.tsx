import type { JSX } from "react";

const formats = {
  date: new Intl.DateTimeFormat(undefined, { dateStyle: "medium" }),
  "date-time": new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  }),
} satisfies Record<string, Intl.DateTimeFormat>;

export function Timestamp({
  value,
  format = "date-time",
}: {
  readonly value: string;
  readonly format?: keyof typeof formats;
}): JSX.Element {
  return (
    <time dateTime={value}>{formats[format].format(new Date(value))}</time>
  );
}
