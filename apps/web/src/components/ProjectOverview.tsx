import GroupsOutlined from "@mui/icons-material/GroupsOutlined";
import Avatar from "@mui/material/Avatar";
import Paper from "@mui/material/Paper";
import Typography from "@mui/material/Typography";
import type { JSX } from "react";

import { useCurrentProject } from "@/components/useCurrentProject";

export function ProjectOverview(): JSX.Element | null {
  const project = useCurrentProject();
  if (!project) return null;
  const facts = [
    ["Sandbox limit", String(project.max_sandboxes)],
    ["Harness", `v${project.harness_version}`],
  ] as const;
  return (
    <div className="flex flex-col gap-4">
      <section
        aria-labelledby="agents-heading"
        className="flex flex-col gap-1.5"
      >
        <Typography id="agents-heading" component="h2" variant="h6">
          Agents
        </Typography>
        <Paper
          variant="outlined"
          className="flex flex-col items-start gap-2 p-3 sm:flex-row sm:items-center"
        >
          <Avatar aria-hidden="true">
            <GroupsOutlined />
          </Avatar>
          <div className="flex max-w-prose flex-col gap-0.5">
            <Typography variant="subtitle1">
              No agents are working yet
            </Typography>
            <Typography variant="body2" color="textSecondary">
              Agents join when the project runtime starts. Their current tasks
              and hand-offs will show up here, and you can brief them from the
              chat panel.
            </Typography>
          </div>
        </Paper>
      </section>
      <dl className="m-0 flex flex-wrap gap-x-6 gap-y-2">
        {facts.map(([label, value]) => (
          <div key={label} className="flex flex-col">
            <Typography component="dt" variant="body2" color="textSecondary">
              {label}
            </Typography>
            <Typography component="dd" variant="subtitle1" className="m-0">
              {value}
            </Typography>
          </div>
        ))}
      </dl>
    </div>
  );
}
