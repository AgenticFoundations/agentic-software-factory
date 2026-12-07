import CheckCircleOutlined from "@mui/icons-material/CheckCircleOutlined";
import DeleteOutlined from "@mui/icons-material/DeleteOutlined";
import PauseCircleOutlined from "@mui/icons-material/PauseCircleOutlined";
import Chip from "@mui/material/Chip";
import type { JSX } from "react";

import type { ProjectStatus } from "@/api/generated/controlPlane";

const statuses = {
  active: { label: "Active", icon: <CheckCircleOutlined /> },
  stopped: { label: "Stopped", icon: <PauseCircleOutlined /> },
  deleted: { label: "Deleted", icon: <DeleteOutlined /> },
} as const;

export function ProjectStatusChip({
  status,
}: {
  readonly status: ProjectStatus;
}): JSX.Element {
  return (
    <Chip
      color={status === "active" ? "success" : "default"}
      size="small"
      variant="outlined"
      {...statuses[status]}
    />
  );
}
