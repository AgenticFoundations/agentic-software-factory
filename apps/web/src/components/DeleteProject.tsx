import DeleteOutlined from "@mui/icons-material/DeleteOutlined";
import Button from "@mui/material/Button";
import TextField from "@mui/material/TextField";
import { useNavigate } from "@tanstack/react-router";
import { useState, type JSX, type SubmitEvent } from "react";

import { type Project, useDeleteProject } from "@/api/generated/controlPlane";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { MutationError } from "@/components/MutationError";
import { useProjectSync } from "@/components/useProjectSync";

function DeleteDialog({
  open,
  project,
  onClose,
}: {
  readonly open: boolean;
  readonly project: Project;
  readonly onClose: () => void;
}): JSX.Element {
  const [confirmation, setConfirmation] = useState("");
  const navigate = useNavigate();
  const lifecycle = useProjectSync(project.id);
  const remove = useDeleteProject({
    mutation: {
      ...lifecycle,
      onSuccess: async (deleted) => {
        await lifecycle.onSuccess(deleted);
        await navigate({ to: "/projects" });
      },
    },
  });
  const isSlugUnconfirmed = confirmation !== project.slug;

  function submit(event: SubmitEvent<HTMLFormElement>): void {
    event.preventDefault();
    // Enter in the slug field submits the form; only a matching slug may delete.
    if (isSlugUnconfirmed) return;
    remove.mutate({ projectId: project.id });
  }
  return (
    <ConfirmDialog
      open={open}
      title={`Delete ${project.name}?`}
      description="Deleting permanently removes project data. Settings are kept and the slug stays reserved."
      confirmLabel="Delete project"
      confirmColor="error"
      confirmDisabled={isSlugUnconfirmed}
      isPending={remove.isPending}
      onConfirm={() => {
        remove.mutate({ projectId: project.id });
      }}
      onClose={onClose}
    >
      <form noValidate onSubmit={submit} className="mt-2">
        <fieldset
          disabled={remove.isPending}
          className="m-0 flex min-w-0 flex-col gap-2 border-0 p-0"
        >
          <TextField
            autoComplete="off"
            label={`Type ${project.slug} to confirm`}
            value={confirmation}
            onChange={(event) => {
              setConfirmation(event.target.value);
            }}
          />
          <MutationError mutation={remove} />
        </fieldset>
      </form>
    </ConfirmDialog>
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
      <DeleteDialog
        open={open}
        project={project}
        onClose={() => {
          setOpen(false);
        }}
      />
    </>
  );
}
