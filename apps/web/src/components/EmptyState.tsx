import Typography from "@mui/material/Typography";
import type { JSX, ReactNode } from "react";

export function EmptyState({
  avatar,
  title,
  headingLevel = "h2",
  children,
}: {
  readonly avatar: ReactNode;
  readonly title: string;
  readonly headingLevel?: "h2" | "h3" | "h4";
  readonly children: ReactNode;
}): JSX.Element {
  return (
    <div className="flex items-start gap-2 px-3 py-4 sm:gap-3 sm:px-4">
      {avatar}
      <div className="flex max-w-prose min-w-0 flex-col gap-0.5">
        <Typography
          variant="subtitle1"
          component={headingLevel}
          className="wrap-anywhere"
        >
          {title}
        </Typography>
        <Typography
          variant="body2"
          color="textSecondary"
          className="wrap-anywhere"
        >
          {children}
        </Typography>
      </div>
    </div>
  );
}
