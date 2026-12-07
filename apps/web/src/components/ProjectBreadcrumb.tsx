import ChevronRight from "@mui/icons-material/ChevronRight";
import Breadcrumbs from "@mui/material/Breadcrumbs";
import MuiLink from "@mui/material/Link";
import { Link } from "@tanstack/react-router";
import type { JSX } from "react";

import { ProjectSwitcher } from "@/components/ProjectSwitcher";

export function ProjectBreadcrumb(): JSX.Element {
  return (
    <Breadcrumbs
      aria-label="Breadcrumb"
      separator={<ChevronRight fontSize="small" color="disabled" />}
      className="-mt-0.5"
    >
      <MuiLink
        component={Link}
        to="/projects"
        variant="body1"
        underline="hover"
        color="textSecondary"
      >
        Projects
      </MuiLink>
      <ProjectSwitcher />
    </Breadcrumbs>
  );
}
