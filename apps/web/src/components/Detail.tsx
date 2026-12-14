import Typography from "@mui/material/Typography";
import type { JSX, ReactNode } from "react";

export function Detail({
  label,
  hint,
  children,
}: {
  readonly label: string;
  readonly hint?: string;
  readonly children: ReactNode;
}): JSX.Element {
  return (
    <div className="grid gap-0.5 px-3 py-1.5 sm:grid-cols-3 sm:gap-2">
      <dt>
        <Typography variant="body2" color="textSecondary">
          {label}
        </Typography>
      </dt>
      <dd className="m-0 flex min-w-0 flex-col sm:col-span-2">
        <div className="flex min-h-4 min-w-0 items-center gap-0.5 wrap-anywhere">
          {children}
        </div>
        {hint !== undefined && (
          <Typography variant="caption" color="textSecondary">
            {hint}
          </Typography>
        )}
      </dd>
    </div>
  );
}
