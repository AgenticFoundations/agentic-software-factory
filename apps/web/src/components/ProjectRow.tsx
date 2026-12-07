import Avatar from "@mui/material/Avatar";
import MuiLink from "@mui/material/Link";
import TableCell from "@mui/material/TableCell";
import TableRow from "@mui/material/TableRow";
import Typography from "@mui/material/Typography";
import { createLink } from "@tanstack/react-router";
import type { JSX } from "react";

import type { Project } from "@/api/generated/controlPlane";
import { ProjectStatusChip } from "@/components/ProjectStatusChip";

const WorkspaceLink = createLink(MuiLink);
const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: "medium" });

export function ProjectRow({
  project,
}: {
  readonly project: Project;
}): JSX.Element {
  return (
    <TableRow hover className="relative">
      <TableCell component="th" scope="row">
        <div className="flex min-w-0 items-center gap-1.5">
          <Avatar aria-hidden="true" variant="rounded">
            {project.name.trim().slice(0, 2).toLocaleUpperCase()}
          </Avatar>
          <div className="min-w-0">
            <WorkspaceLink
              to="/projects/$projectId"
              params={{ projectId: project.id }}
              variant="subtitle1"
              color="inherit"
              underline="hover"
              className="block truncate after:absolute after:inset-0"
              title={project.name}
            >
              {project.name}
            </WorkspaceLink>
            <Typography
              variant="body2"
              color="textSecondary"
              className="truncate"
            >
              {project.description === "" ? project.slug : project.description}
            </Typography>
          </div>
        </div>
      </TableCell>
      <TableCell>
        <ProjectStatusChip status={project.status} />
      </TableCell>
      <TableCell className="hidden sm:table-cell">
        <time dateTime={project.updated_at}>
          {dateFormat.format(new Date(project.updated_at))}
        </time>
      </TableCell>
    </TableRow>
  );
}
