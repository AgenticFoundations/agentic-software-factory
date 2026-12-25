import HistoryOutlined from "@mui/icons-material/HistoryOutlined";
import Avatar from "@mui/material/Avatar";
import Paper from "@mui/material/Paper";
import Table from "@mui/material/Table";
import TableBody from "@mui/material/TableBody";
import TableCell from "@mui/material/TableCell";
import TableHead from "@mui/material/TableHead";
import TableRow from "@mui/material/TableRow";
import Typography from "@mui/material/Typography";
import type { JSX } from "react";

import {
  useListEventsInfinite,
  useListTasks,
  type ProjectEvent,
} from "@/api/generated/runtime";
import { EmptyState } from "@/components/EmptyState";
import { eventDetail, eventLine } from "@/components/eventWords";
import { PagedList } from "@/components/PagedList";
import { Timestamp } from "@/components/Timestamp";
import { useCurrentProject } from "@/components/useCurrentProject";
import { WORK_REFETCH_MS } from "@/components/workRefetchInterval";

function EventRow({
  event,
  taskTitle,
}: {
  readonly event: ProjectEvent;
  readonly taskTitle: string | undefined;
}): JSX.Element {
  const detail = eventDetail(event);
  return (
    <TableRow>
      <TableCell>
        <Typography variant="body1" className="wrap-anywhere">
          {eventLine(event)}
        </Typography>
        {detail !== undefined && (
          <Typography
            variant="body2"
            color="textSecondary"
            className="line-clamp-2 wrap-anywhere"
          >
            {detail}
          </Typography>
        )}
        {taskTitle !== undefined && (
          <Typography
            variant="caption"
            color="textSecondary"
            className="wrap-anywhere"
          >
            Task: {taskTitle}
          </Typography>
        )}
      </TableCell>
      <TableCell className="align-top">
        <Typography variant="body2" color="textSecondary">
          <Timestamp value={event.created_at} />
        </Typography>
      </TableCell>
    </TableRow>
  );
}

export function ProjectTimeline(): JSX.Element {
  const project = useCurrentProject();
  const query = useListEventsInfinite(project.id, undefined, {
    query: {
      initialPageParam: undefined,
      getNextPageParam: (page) => page.next_cursor ?? undefined,
      refetchInterval: WORK_REFETCH_MS,
    },
  });
  // Titles only: while the board loads or can't load, a task shows by its id.
  const tasks = useListTasks(project.id, {
    query: { refetchInterval: WORK_REFETCH_MS },
  });
  const titles = new Map(
    tasks.data?.items.map((task) => [task.id, task.title]),
  );
  const events = query.data?.pages.flatMap((page) => page.items);
  return (
    <div className="flex flex-col gap-2">
      <PagedList
        query={query}
        loadingLabel="Loading the timeline"
        moreLabel="Load older events"
      >
        {events && (
          <Paper variant="outlined" className="overflow-hidden">
            {events.length === 0 ? (
              <EmptyState
                avatar={
                  <Avatar>
                    <HistoryOutlined />
                  </Avatar>
                }
                title="Nothing has happened yet"
              >
                Brief the product manager in the chat, and the work it starts
                shows here.
              </EmptyState>
            ) : (
              <Table
                aria-label="Timeline, newest first"
                className="table-fixed"
              >
                <TableHead>
                  <TableRow>
                    <TableCell>What happened</TableCell>
                    <TableCell className="w-16 sm:w-20">When</TableCell>
                  </TableRow>
                </TableHead>
                <TableBody>
                  {events.map((event) => (
                    <EventRow
                      key={event.id}
                      event={event}
                      taskTitle={
                        event.task === null
                          ? undefined
                          : (titles.get(event.task) ?? event.task)
                      }
                    />
                  ))}
                </TableBody>
              </Table>
            )}
          </Paper>
        )}
      </PagedList>
    </div>
  );
}
