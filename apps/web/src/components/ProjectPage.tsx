import Container from "@mui/material/Container";
import LinearProgress from "@mui/material/LinearProgress";
import Typography from "@mui/material/Typography";
import useMediaQuery from "@mui/material/useMediaQuery";
import { Outlet, useParams } from "@tanstack/react-router";
import type { JSX } from "react";

import { useGetProject } from "@/api/generated/controlPlane";
import { PageHeading } from "@/components/PageHeading";
import { ProjectStatusChip } from "@/components/ProjectStatusChip";
import { RetryAlert } from "@/components/RetryAlert";
import {
  DesktopNavigation,
  MobileNavigation,
} from "@/components/WorkspaceNavigation";
import { theme } from "@/theme";

export function ProjectPage(): JSX.Element {
  const { projectId } = useParams({ from: "/projects/$projectId" });
  const query = useGetProject(projectId);
  const project = query.data;
  const isDesktop = useMediaQuery(theme.breakpoints.up("md"));
  const projectName = project?.name ?? "Project";
  return (
    <div className="flex flex-1 flex-col md:min-h-0 md:flex-row">
      {isDesktop && <DesktopNavigation projectId={projectId} />}
      <main className="min-w-0 flex-1 px-2 py-3 sm:px-5 sm:py-5 md:overflow-y-auto">
        <Container
          disableGutters
          maxWidth="lg"
          className="mx-0 flex flex-col gap-3"
        >
          <PageHeading
            title={projectName}
            badge={project && <ProjectStatusChip status={project.status} />}
            action={
              !isDesktop && (
                <MobileNavigation
                  projectId={projectId}
                  projectName={projectName}
                />
              )
            }
          />
          {query.isPending && <LinearProgress aria-label="Loading project" />}
          {query.isError && (
            <RetryAlert
              message={query.error.message}
              onRetry={() => void query.refetch()}
            />
          )}
          {project && (
            <>
              {project.description !== "" && (
                <Typography
                  variant="body1"
                  className="max-w-prose wrap-anywhere"
                  color="textSecondary"
                >
                  {project.description}
                </Typography>
              )}
              <Outlet />
            </>
          )}
        </Container>
      </main>
    </div>
  );
}
