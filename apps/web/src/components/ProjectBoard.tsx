import ViewKanbanOutlined from "@mui/icons-material/ViewKanbanOutlined";
import WarningAmberOutlined from "@mui/icons-material/WarningAmberOutlined";
import Avatar from "@mui/material/Avatar";
import LinearProgress from "@mui/material/LinearProgress";
import Paper from "@mui/material/Paper";
import Typography from "@mui/material/Typography";
import type { JSX } from "react";

import {
  useListTasks,
  type Task,
  type TaskStatus,
} from "@/api/generated/runtime";
import { EmptyState } from "@/components/EmptyState";
import { ProjectNotRunning } from "@/components/ProjectNotRunning";
import { RetryAlert } from "@/components/RetryAlert";
import { RUNTIME_POLL_INTERVAL_MS } from "@/components/runtimePollInterval";
import { useCurrentProject } from "@/components/useCurrentProject";

const COLUMNS: readonly { status: TaskStatus; label: string }[] = [
  { status: "to_do", label: "To do" },
  { status: "in_progress", label: "In progress" },
  { status: "blocked", label: "Blocked" },
  { status: "done", label: "Done" },
];

function TaskCard({ task }: { readonly task: Task }): JSX.Element {
  return (
    <Paper
      component="li"
      variant="outlined"
      className="flex flex-col gap-0.5 p-2"
    >
      <Typography variant="subtitle2" className="wrap-anywhere">
        {task.title}
      </Typography>
      {task.assignee !== null && (
        <Typography variant="body2" color="textSecondary">
          {task.assignee}
        </Typography>
      )}
      {task.blocked_reason !== null && (
        <Typography
          variant="body2"
          color="warning.main"
          className="flex items-start gap-0.5 wrap-anywhere whitespace-pre-wrap"
        >
          <WarningAmberOutlined fontSize="small" />
          {task.blocked_reason}
        </Typography>
      )}
    </Paper>
  );
}

function Columns({ tasks }: { readonly tasks: readonly Task[] }): JSX.Element {
  if (tasks.length === 0)
    return (
      <Paper variant="outlined" className="overflow-hidden">
        <EmptyState
          avatar={
            <Avatar>
              <ViewKanbanOutlined />
            </Avatar>
          }
          title="No tasks yet"
        >
          Once the design is approved, the manager plans the work into tasks and
          they show here.
        </EmptyState>
      </Paper>
    );
  return (
    // Columns follow the space the page leaves, which the docked chat narrows.
    <div className="@container">
      <div className="grid grid-cols-1 gap-3 @md:grid-cols-2 @4xl:grid-cols-4">
        {COLUMNS.map(({ status, label }) => {
          const inColumn = tasks.filter((task) => task.status === status);
          return (
            <section
              key={status}
              aria-label={label}
              className="flex flex-col gap-1"
            >
              <Typography variant="subtitle1" component="h2">
                {label}{" "}
                <Typography component="span" color="textSecondary">
                  {inColumn.length}
                </Typography>
              </Typography>
              {inColumn.length === 0 ? (
                <Typography variant="body2" color="textSecondary">
                  No tasks
                </Typography>
              ) : (
                <ul className="m-0 flex list-none flex-col gap-1 p-0">
                  {inColumn.map((task) => (
                    <TaskCard key={task.id} task={task} />
                  ))}
                </ul>
              )}
            </section>
          );
        })}
      </div>
    </div>
  );
}

export function ProjectBoard(): JSX.Element {
  const project = useCurrentProject();
  const isActive = project.state === "active";
  const tasks = useListTasks(project.id, {
    query: { enabled: isActive, refetchInterval: RUNTIME_POLL_INTERVAL_MS },
  });
  if (!isActive)
    return (
      <ProjectNotRunning>Once it runs, its tasks show here.</ProjectNotRunning>
    );
  return (
    <div className="flex flex-col gap-2">
      {tasks.isPending && <LinearProgress aria-label="Loading tasks" />}
      {tasks.error !== null && (
        <RetryAlert
          message={tasks.error.message}
          onRetry={() => void tasks.refetch()}
        />
      )}
      {tasks.data && <Columns tasks={tasks.data.items} />}
    </div>
  );
}
