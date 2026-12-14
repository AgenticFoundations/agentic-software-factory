import Typography from "@mui/material/Typography";
import type { JSX } from "react";

import { ProjectAgents } from "@/components/ProjectAgents";
import { useCurrentProject } from "@/components/useCurrentProject";

export function ProjectOverview(): JSX.Element {
  const project = useCurrentProject();
  const facts = [
    ["Sandbox limit", String(project.max_sandboxes)],
    ["Harness", `v${project.harness_version}`],
  ] as const;
  return (
    <div className="flex flex-col gap-4">
      <ProjectAgents />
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
