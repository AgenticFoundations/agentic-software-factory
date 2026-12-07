import Button from "@mui/material/Button";
import Typography from "@mui/material/Typography";
import { Link } from "@tanstack/react-router";
import type { JSX } from "react";

export function NotFoundPage(): JSX.Element {
  return (
    <main className="flex flex-1 flex-col items-center justify-center gap-2">
      <Typography color="textSecondary" variant="overline">
        404
      </Typography>
      <Typography component="h1" variant="h3">
        Page not found
      </Typography>
      <Button component={Link} to="/" variant="contained">
        Back to home
      </Button>
    </main>
  );
}
