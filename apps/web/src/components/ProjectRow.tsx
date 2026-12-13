import WarningAmberOutlined from "@mui/icons-material/WarningAmberOutlined";
import Avatar from "@mui/material/Avatar";
import MuiLink from "@mui/material/Link";
import TableCell from "@mui/material/TableCell";
import TableRow from "@mui/material/TableRow";
import Typography from "@mui/material/Typography";
import { createLink } from "@tanstack/react-router";
import type { JSX } from "react";

import type { Project } from "@/api/generated/controlPlane";
import { ProjectStateChip } from "@/components/ProjectStateChip";

const ProjectLink = createLink(MuiLink);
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
            <ProjectLink
              to="/projects/$projectId"
              params={{ projectId: project.id }}
              variant="subtitle1"
              color="inherit"
              underline="hover"
              className="block truncate after:absolute after:inset-0"
              title={project.name}
            >
              {project.name}
            </ProjectLink>
            <Typography
              variant="body2"
              color="textSecondary"
              className="truncate"
            >
              {project.description === "" ? project.slug : project.description}
            </Typography>
            {project.state_reason !== null && (
              <Typography
                variant="body2"
                color="warning.main"
                className="flex items-start gap-0.5 wrap-anywhere"
              >
                <WarningAmberOutlined fontSize="small" />
                {project.state_reason}
              </Typography>
            )}
          </div>
        </div>
      </TableCell>
      <TableCell>
        <ProjectStateChip state={project.state} />
      </TableCell>
      <TableCell className="hidden sm:table-cell">
        <time dateTime={project.updated_at}>
          {dateFormat.format(new Date(project.updated_at))}
        </time>
      </TableCell>
    </TableRow>
  );
}
