import ChevronRight from "@mui/icons-material/ChevronRight";
import MuiLink from "@mui/material/Link";
import { Link } from "@tanstack/react-router";
import type { JSX } from "react";

import { ProjectSwitcher } from "@/components/ProjectSwitcher";

export function ProjectBreadcrumb({
  projectId,
}: {
  readonly projectId: string;
}): JSX.Element {
  return (
    <nav aria-label="Breadcrumb" className="-mt-0.5 flex min-w-0 items-center">
      <MuiLink
        component={Link}
        to="/projects"
        variant="body1"
        underline="hover"
        color="textSecondary"
      >
        Projects
      </MuiLink>
      <ChevronRight
        aria-hidden="true"
        fontSize="small"
        color="disabled"
        className="mx-0.5 shrink-0"
      />
      <ProjectSwitcher projectId={projectId} />
    </nav>
  );
}
