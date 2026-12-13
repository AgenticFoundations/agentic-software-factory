import PlayArrowOutlined from "@mui/icons-material/PlayArrowOutlined";
import StopCircleOutlined from "@mui/icons-material/StopCircleOutlined";
import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogContentText from "@mui/material/DialogContentText";
import DialogTitle from "@mui/material/DialogTitle";
import { useState, type JSX } from "react";

import {
  type Project,
  useStartProject,
  useStopProject,
} from "@/api/generated/controlPlane";
import { useProjectLifecycleCallbacks } from "@/components/useCacheProject";

export function StopProject({
  project,
}: {
  readonly project: Project;
}): JSX.Element {
  const [open, setOpen] = useState(false);
  const stop = useStopProject({
    mutation: useProjectLifecycleCallbacks(project.id),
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
      <Dialog
        open={open}
        onClose={stop.isPending ? undefined : close}
        maxWidth="xs"
      >
        <DialogTitle>Stop {project.name}?</DialogTitle>
        <DialogContent>
          <DialogContentText>
            Stopping removes all sandboxes and their files. Your project
            settings are kept. Starting again creates fresh sandboxes.
          </DialogContentText>
          {stop.isError && <Alert severity="error">{stop.error.message}</Alert>}
        </DialogContent>
        <DialogActions>
          <Button disabled={stop.isPending} onClick={close}>
            Cancel
          </Button>
          <Button
            variant="contained"
            color="error"
            loading={stop.isPending}
            onClick={() => {
              stop.mutate({ projectId: project.id });
            }}
          >
            Stop project
          </Button>
        </DialogActions>
      </Dialog>
    </>
  );
}

export function StartProject({
  project,
}: {
  readonly project: Project;
}): JSX.Element {
  const start = useStartProject({
    mutation: useProjectLifecycleCallbacks(project.id),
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
      {start.isError && (
        <Alert severity="error" className="col-span-full wrap-anywhere">
          {start.error.message}
        </Alert>
      )}
    </>
  );
}
