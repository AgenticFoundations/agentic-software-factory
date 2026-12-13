import DeleteOutlined from "@mui/icons-material/DeleteOutlined";
import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogContentText from "@mui/material/DialogContentText";
import DialogTitle from "@mui/material/DialogTitle";
import TextField from "@mui/material/TextField";
import { useNavigate } from "@tanstack/react-router";
import { useId, useState, type JSX, type SubmitEvent } from "react";

import { type Project, useDeleteProject } from "@/api/generated/controlPlane";
import { useProjectLifecycleCallbacks } from "@/components/useCacheProject";

function DeleteDialog({
  project,
  onClose,
}: {
  readonly project: Project;
  readonly onClose: () => void;
}): JSX.Element {
  const titleId = useId();
  const [confirmation, setConfirmation] = useState("");
  const navigate = useNavigate();
  const lifecycle = useProjectLifecycleCallbacks(project.id);
  const remove = useDeleteProject({
    mutation: {
      ...lifecycle,
      onSuccess: async (deleted) => {
        await lifecycle.onSuccess(deleted);
        await navigate({ to: "/projects" });
      },
    },
  });

  function submit(event: SubmitEvent<HTMLFormElement>): void {
    event.preventDefault();
    remove.mutate({ projectId: project.id });
  }
  return (
    <Dialog
      open
      fullWidth
      maxWidth="xs"
      aria-labelledby={titleId}
      onClose={remove.isPending ? undefined : onClose}
    >
      <form onSubmit={submit} className="flex min-h-0 flex-col">
        <DialogTitle id={titleId}>Delete {project.name}?</DialogTitle>
        <DialogContent dividers>
          <fieldset
            disabled={remove.isPending}
            className="m-0 flex min-w-0 flex-col gap-2 border-0 p-0"
          >
            <DialogContentText>
              Deleting permanently removes project data. Settings are kept and
              the slug stays reserved.
            </DialogContentText>
            <TextField
              autoComplete="off"
              label={`Type ${project.slug} to confirm`}
              value={confirmation}
              onChange={(event) => {
                setConfirmation(event.target.value);
              }}
            />
            {remove.isError && (
              <Alert severity="error">{remove.error.message}</Alert>
            )}
          </fieldset>
        </DialogContent>
        <DialogActions>
          <Button onClick={onClose} disabled={remove.isPending}>
            Cancel
          </Button>
          <Button
            type="submit"
            color="error"
            variant="contained"
            disabled={confirmation !== project.slug}
            loading={remove.isPending}
          >
            Delete project
          </Button>
        </DialogActions>
      </form>
    </Dialog>
  );
}

export function DeleteProject({
  project,
}: {
  readonly project: Project;
}): JSX.Element {
  const [open, setOpen] = useState(false);
  return (
    <>
      <Button
        variant="outlined"
        color="error"
        startIcon={<DeleteOutlined />}
        onClick={() => {
          setOpen(true);
        }}
      >
        Delete project
      </Button>
      {open && (
        <DeleteDialog
          project={project}
          onClose={() => {
            setOpen(false);
          }}
        />
      )}
    </>
  );
}
