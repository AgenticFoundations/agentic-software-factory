import ChevronRight from "@mui/icons-material/ChevronRight";
import Breadcrumbs from "@mui/material/Breadcrumbs";
import { type ToPathOption } from "@tanstack/react-router";
import type { JSX, ReactNode } from "react";

import { AppLink } from "@/components/AppLink";

export function AppBreadcrumb({
  root,
  children,
}: {
  readonly root: { label: string; to: ToPathOption };
  readonly children?: ReactNode;
}): JSX.Element {
  return (
    <Breadcrumbs
      aria-label="Breadcrumb"
      separator={<ChevronRight fontSize="small" color="disabled" />}
      className="-mt-0.5"
    >
      <AppLink
        to={root.to}
        variant="body1"
        underline="hover"
        color="textSecondary"
      >
        {root.label}
      </AppLink>
      {children}
    </Breadcrumbs>
  );
}
