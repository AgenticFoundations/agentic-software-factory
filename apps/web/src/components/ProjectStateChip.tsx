import CheckCircleOutlined from "@mui/icons-material/CheckCircleOutlined";
import DeleteOutlined from "@mui/icons-material/DeleteOutlined";
import HourglassEmptyOutlined from "@mui/icons-material/HourglassEmptyOutlined";
import PauseCircleOutlined from "@mui/icons-material/PauseCircleOutlined";
import Chip from "@mui/material/Chip";
import type { JSX } from "react";

import type { ProjectState } from "@/api/generated/controlPlane";

const states = {
  creating: { label: "Creating", icon: <HourglassEmptyOutlined /> },
  active: { label: "Active", icon: <CheckCircleOutlined /> },
  stopping: { label: "Stopping", icon: <HourglassEmptyOutlined /> },
  stopped: { label: "Stopped", icon: <PauseCircleOutlined /> },
  starting: { label: "Starting", icon: <HourglassEmptyOutlined /> },
  deleting: { label: "Deleting", icon: <HourglassEmptyOutlined /> },
  deleted: { label: "Deleted", icon: <DeleteOutlined /> },
} as const;

export function ProjectStateChip({
  state,
}: {
  readonly state: ProjectState;
}): JSX.Element {
  return (
    <Chip
      color={state === "active" ? "success" : "default"}
      size="small"
      variant="outlined"
      {...states[state]}
    />
  );
}
