import Paper from "@mui/material/Paper";
import Typography from "@mui/material/Typography";
import { useId, type JSX, type ReactNode } from "react";

export function SettingsSection({
  title,
  description,
  danger = false,
  children,
}: {
  readonly title: string;
  readonly description: string;
  readonly danger?: boolean;
  readonly children: ReactNode;
}): JSX.Element {
  const titleId = useId();
  return (
    <section
      aria-labelledby={titleId}
      className="grid gap-2 lg:grid-cols-3 lg:gap-4"
    >
      <div className="flex max-w-prose flex-col gap-0.5">
        <Typography id={titleId} component="h2" variant="subtitle1">
          {title}
        </Typography>
        <Typography variant="body2" color="textSecondary">
          {description}
        </Typography>
      </div>
      <Paper
        variant="outlined"
        className={`@container min-w-0 overflow-hidden lg:col-span-2 ${danger ? "border-error" : ""}`}
      >
        {children}
      </Paper>
    </section>
  );
}
