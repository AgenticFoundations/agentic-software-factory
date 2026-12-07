import Typography from "@mui/material/Typography";
import type { JSX, ReactNode } from "react";

export function PageHeading({
  title,
  badge,
  action,
}: {
  readonly title: string;
  readonly badge?: ReactNode;
  readonly action?: ReactNode;
}): JSX.Element {
  return (
    <div className="flex flex-wrap items-center justify-between gap-2">
      <div className="flex min-w-0 flex-wrap items-center gap-1.5">
        <Typography component="h1" variant="h4" className="wrap-anywhere">
          {title}
        </Typography>
        {badge}
      </div>
      {action}
    </div>
  );
}
