import Paper from "@mui/material/Paper";
import useMediaQuery from "@mui/material/useMediaQuery";
import type { JSX, ReactNode } from "react";

import { theme } from "@/theme";

// Pages share one surface, left edge and padding, so content doesn't shift between them.
export function PageSurface({
  children,
}: {
  readonly children: ReactNode;
}): JSX.Element {
  const isDesktop = useMediaQuery(theme.breakpoints.up("md"));
  return (
    <Paper
      variant={isDesktop ? "outlined" : "elevation"}
      elevation={0}
      square={!isDesktop}
      className="flex min-w-0 flex-1 flex-col overflow-hidden"
    >
      <main className="min-h-0 min-w-0 flex-1 overflow-y-auto px-2 pt-2 pb-6 sm:px-4 sm:pt-3">
        <div className="flex flex-col gap-3">{children}</div>
      </main>
    </Paper>
  );
}
