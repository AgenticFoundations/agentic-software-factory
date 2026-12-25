import PowerSettingsNewOutlined from "@mui/icons-material/PowerSettingsNewOutlined";
import Avatar from "@mui/material/Avatar";
import Paper from "@mui/material/Paper";
import type { JSX, ReactNode } from "react";

import { EmptyState } from "@/components/EmptyState";

// Only an active project's runtime answers, so its work can't be read until it runs again.
export function ProjectNotRunning({
  children,
}: {
  readonly children: ReactNode;
}): JSX.Element {
  return (
    <Paper variant="outlined" className="overflow-hidden">
      <EmptyState
        avatar={
          <Avatar>
            <PowerSettingsNewOutlined />
          </Avatar>
        }
        title="The project isn't running"
      >
        {children}
      </EmptyState>
    </Paper>
  );
}
