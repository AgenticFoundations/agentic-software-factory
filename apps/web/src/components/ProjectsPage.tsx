import Add from "@mui/icons-material/Add";
import FolderOpenOutlined from "@mui/icons-material/FolderOpenOutlined";
import Avatar from "@mui/material/Avatar";
import Button from "@mui/material/Button";
import LinearProgress from "@mui/material/LinearProgress";
import Paper from "@mui/material/Paper";
import Table from "@mui/material/Table";
import TableBody from "@mui/material/TableBody";
import TableCell from "@mui/material/TableCell";
import TableHead from "@mui/material/TableHead";
import TableRow from "@mui/material/TableRow";
import Typography from "@mui/material/Typography";
import { infiniteQueryOptions, useInfiniteQuery } from "@tanstack/react-query";
import { useState, type JSX } from "react";

import {
  getListProjectsQueryKey,
  listProjects,
} from "@/api/generated/controlPlane";
import { CreateProjectDialog } from "@/components/CreateProjectDialog";
import { PageHeading } from "@/components/PageHeading";
import { PageSurface } from "@/components/PageSurface";
import { projectRefetchInterval } from "@/components/projectRefetchInterval";
import { ProjectRow } from "@/components/ProjectRow";
import { RetryAlert } from "@/components/RetryAlert";

const projectsOptions = infiniteQueryOptions({
  // Its own key: infinite and plain list queries cache different data shapes and must not share an entry.
  queryKey: [...getListProjectsQueryKey(), "infinite"],
  queryFn: ({ pageParam, signal }) =>
    listProjects(pageParam === null ? {} : { cursor: pageParam }, { signal }),
  initialPageParam: null as string | null,
  getNextPageParam: (page) => page.next_cursor,
  refetchInterval: ({ state }) =>
    projectRefetchInterval(state.data?.pages.flatMap((page) => page.items)),
});

function ProjectList(): JSX.Element {
  const query = useInfiniteQuery(projectsOptions);
  const projects = query.data?.pages.flatMap((page) => page.items);
  return (
    <>
      {query.isPending && <LinearProgress aria-label="Loading projects" />}
      {query.isError && (
        <RetryAlert
          message={query.error.message}
          onRetry={() =>
            void (query.isFetchNextPageError
              ? query.fetchNextPage()
              : query.refetch())
          }
        />
      )}
      {projects && (
        <Paper variant="outlined" className="overflow-hidden">
          {projects.length === 0 ? (
            <div className="flex items-center gap-2 px-3 py-4 sm:gap-3 sm:px-4">
              <Avatar variant="rounded">
                <FolderOpenOutlined />
              </Avatar>
              <div>
                <Typography variant="subtitle1" component="h2">
                  No projects yet
                </Typography>
                <Typography variant="body2" color="textSecondary">
                  Create one to brief a team of agents.
                </Typography>
              </div>
            </div>
          ) : (
            <Table aria-label="Projects, newest first" className="table-fixed">
              <TableHead>
                <TableRow>
                  <TableCell>Project</TableCell>
                  <TableCell className="w-15 sm:w-20">Status</TableCell>
                  <TableCell className="hidden w-24 sm:table-cell">
                    Last updated
                  </TableCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {projects.map((project) => (
                  <ProjectRow key={project.id} project={project} />
                ))}
              </TableBody>
            </Table>
          )}
        </Paper>
      )}
      {query.hasNextPage && !query.isFetchNextPageError && (
        <Button
          variant="outlined"
          className="self-center"
          loading={query.isFetchingNextPage}
          onClick={() => void query.fetchNextPage()}
        >
          Load more projects
        </Button>
      )}
    </>
  );
}

export function ProjectsPage(): JSX.Element {
  const [creating, setCreating] = useState(false);
  return (
    <PageSurface>
      <PageHeading
        title="Projects"
        action={
          <Button
            variant="contained"
            startIcon={<Add />}
            onClick={() => {
              setCreating(true);
            }}
          >
            New project
          </Button>
        }
      />
      <ProjectList />
      {creating && (
        <CreateProjectDialog
          onClose={() => {
            setCreating(false);
          }}
        />
      )}
    </PageSurface>
  );
}
