import CheckCircleOutlined from "@mui/icons-material/CheckCircleOutlined";
import DeleteOutlined from "@mui/icons-material/DeleteOutlined";
import PauseCircleOutlined from "@mui/icons-material/PauseCircleOutlined";
import Chip from "@mui/material/Chip";
import CircularProgress from "@mui/material/CircularProgress";
import type { JSX } from "react";

import type { ProjectState } from "@/api/generated/controlPlane";

const progress = (
  <CircularProgress size="1em" color="inherit" aria-hidden="true" />
);
const states = {
  creating: { label: "Creating", icon: progress },
  active: { label: "Active", icon: <CheckCircleOutlined /> },
  stopping: { label: "Stopping", icon: progress },
  stopped: { label: "Stopped", icon: <PauseCircleOutlined /> },
  starting: { label: "Starting", icon: progress },
  deleting: { label: "Deleting", icon: progress },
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
