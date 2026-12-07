import Typography from "@mui/material/Typography";
import type { JSX } from "react";

import { useGetProject } from "@/api/generated/controlPlane";

export function ProjectCrumb({
  projectId,
}: {
  readonly projectId: string;
}): JSX.Element {
  const { data } = useGetProject(projectId, { query: { enabled: false } });
  return (
    <>
      <span aria-hidden="true">/</span>
      <Typography variant="subtitle2" className="min-w-0 truncate">
        {data?.name ?? "Workspace"}
      </Typography>
    </>
  );
}
