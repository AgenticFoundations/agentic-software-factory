import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogTitle from "@mui/material/DialogTitle";
import TextField from "@mui/material/TextField";
import { useId, type JSX, type SubmitEvent } from "react";
import { z } from "zod";

import { useCreateProject } from "@/api/generated/controlPlane";
import { useCacheProject } from "@/components/useCacheProject";

const projectFields = z.object({
  name: z.string().transform((name) => name.trim()),
  slug: z.string(),
  description: z.string().transform((description) => description.trim()),
  max_sandboxes: z.coerce.number(),
});

export function CreateProjectDialog({
  onClose,
}: {
  readonly onClose: () => void;
}): JSX.Element {
  const titleId = useId();
  const cacheProject = useCacheProject();
  const create = useCreateProject({
    mutation: {
      onSuccess: async (saved) => {
        await cacheProject(saved);
        onClose();
      },
    },
  });

  function submit(event: SubmitEvent<HTMLFormElement>): void {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    create.mutate({ data: projectFields.parse(Object.fromEntries(form)) });
  }
  return (
    <Dialog
      open
      fullWidth
      maxWidth="sm"
      aria-labelledby={titleId}
      onClose={create.isPending ? undefined : onClose}
    >
      <form onSubmit={submit} className="flex min-h-0 flex-col">
        <DialogTitle id={titleId}>New project</DialogTitle>
        <DialogContent dividers>
          <fieldset
            disabled={create.isPending}
            className="m-0 flex min-w-0 flex-col gap-3 border-0 p-0 pt-1"
          >
            <TextField
              required
              label="Project name"
              name="name"
              slotProps={{ htmlInput: { maxLength: 100, pattern: ".*\\S.*" } }}
            />
            <TextField
              required
              label="Project slug"
              name="slug"
              helperText="Permanent identifier. Use lowercase letters, numbers, and internal hyphens."
              slotProps={{
                htmlInput: {
                  maxLength: 40,
                  pattern: "[a-z0-9]([a-z0-9\\-]{0,38}[a-z0-9])?",
                },
              }}
            />
            <TextField
              multiline
              minRows={2}
              label="Description"
              name="description"
              slotProps={{ htmlInput: { maxLength: 2000 } }}
            />
            <TextField
              required
              type="number"
              label="Sandbox limit"
              helperText="Maximum concurrent sandboxes (1–10)."
              name="max_sandboxes"
              defaultValue={1}
              slotProps={{ htmlInput: { min: 1, max: 10 } }}
            />
            {create.isError && (
              <Alert severity="error">{create.error.message}</Alert>
            )}
          </fieldset>
        </DialogContent>
        <DialogActions>
          <Button onClick={onClose} disabled={create.isPending}>
            Cancel
          </Button>
          <Button type="submit" variant="contained" loading={create.isPending}>
            Create project
          </Button>
        </DialogActions>
      </form>
    </Dialog>
  );
}
