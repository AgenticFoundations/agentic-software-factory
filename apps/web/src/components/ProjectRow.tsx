import WarningAmberOutlined from "@mui/icons-material/WarningAmberOutlined";
import TableCell from "@mui/material/TableCell";
import TableRow from "@mui/material/TableRow";
import Typography from "@mui/material/Typography";
import type { JSX } from "react";

import type { Project } from "@/api/generated/controlPlane";
import {
  NameCell,
  NameCellInitials,
  NameCellSecondary,
} from "@/components/NameCell";
import { ProjectStateChip } from "@/components/ProjectStateChip";
import { Timestamp } from "@/components/Timestamp";

export function ProjectRow({
  project,
}: {
  readonly project: Project;
}): JSX.Element {
  return (
    <TableRow hover className="relative">
      <NameCell
        avatar={<NameCellInitials name={project.name} />}
        link={{
          to: "/projects/$projectId",
          params: { projectId: project.id },
        }}
        name={project.name}
      >
        <NameCellSecondary>
          {project.description === "" ? project.slug : project.description}
        </NameCellSecondary>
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
      </NameCell>
      <TableCell>
        <ProjectStateChip state={project.state} />
      </TableCell>
      <TableCell className="hidden sm:table-cell">
        <Timestamp value={project.updated_at} format="date" />
      </TableCell>
    </TableRow>
  );
}
