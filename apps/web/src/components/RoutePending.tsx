import LinearProgress from "@mui/material/LinearProgress";
import Typography from "@mui/material/Typography";
import type { JSX } from "react";

import { PageSurface } from "@/components/PageSurface";

export function RoutePending({
  title,
}: {
  readonly title: string;
}): JSX.Element {
  return (
    <PageSurface>
      <Typography component="h1" className="sr-only">
        {title}
      </Typography>
      <LinearProgress aria-label={title} />
    </PageSurface>
  );
}
