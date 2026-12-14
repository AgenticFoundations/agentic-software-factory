import ChevronRight from "@mui/icons-material/ChevronRight";
import Breadcrumbs from "@mui/material/Breadcrumbs";
import MuiLink from "@mui/material/Link";
import { createLink } from "@tanstack/react-router";
import type { JSX, ReactNode } from "react";

const Link = createLink(MuiLink);

export function AppBreadcrumb({
  root,
  children,
}: {
  readonly root: { label: string; to: string; params?: Record<string, string> };
  readonly children?: ReactNode;
}): JSX.Element {
  return (
    <Breadcrumbs
      aria-label="Breadcrumb"
      separator={<ChevronRight fontSize="small" color="disabled" />}
      className="-mt-0.5"
    >
      <Link {...root} variant="body1" underline="hover" color="textSecondary">
        {root.label}
      </Link>
      {children}
    </Breadcrumbs>
  );
}
