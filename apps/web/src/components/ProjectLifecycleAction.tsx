import PlayArrowOutlined from "@mui/icons-material/PlayArrowOutlined";
import StopCircleOutlined from "@mui/icons-material/StopCircleOutlined";
import Button from "@mui/material/Button";
import { useState, type JSX } from "react";

import {
  type Project,
  useStartProject,
  useStopProject,
} from "@/api/generated/controlPlane";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { MutationError } from "@/components/MutationError";
import { useProjectSync } from "@/components/useProjectSync";

export function StopProject({
  project,
}: {
  readonly project: Project;
}): JSX.Element {
  const [open, setOpen] = useState(false);
  const stop = useStopProject({
    mutation: useProjectSync(project.id),
  });
  function close(): void {
    setOpen(false);
    stop.reset();
  }
  return (
    <>
      <Button
        variant="outlined"
        color="inherit"
        startIcon={<StopCircleOutlined />}
        onClick={() => {
          setOpen(true);
        }}
      >
        Stop project
      </Button>
      <ConfirmDialog
        open={open}
        title={`Stop ${project.name}?`}
        description="Stopping removes all sandboxes and their files. Your project settings are kept. Starting again creates fresh sandboxes."
        confirmLabel="Stop project"
        confirmColor="error"
        isPending={stop.isPending}
        onConfirm={() => {
          stop.mutate({ projectId: project.id });
        }}
        onClose={close}
      >
        <MutationError mutation={stop} className="mt-2" />
      </ConfirmDialog>
    </>
  );
}

export function StartProject({
  project,
}: {
  readonly project: Project;
}): JSX.Element {
  const start = useStartProject({
    mutation: useProjectSync(project.id),
  });
  return (
    <>
      <Button
        variant="outlined"
        startIcon={<PlayArrowOutlined />}
        loading={start.isPending}
        onClick={() => {
          start.mutate({ projectId: project.id });
        }}
      >
        Start project
      </Button>
      <MutationError mutation={start} className="col-span-full wrap-anywhere" />
    </>
  );
}
