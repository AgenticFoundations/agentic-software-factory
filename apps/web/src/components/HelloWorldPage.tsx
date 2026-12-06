import Typography from "@mui/material/Typography";
import type { JSX } from "react";

export function HelloWorldPage(): JSX.Element {
  return (
    <div className="flex flex-1 items-center justify-center">
      <Typography component="h1" variant="h3">
        Hello, world
      </Typography>
    </div>
  );
}
