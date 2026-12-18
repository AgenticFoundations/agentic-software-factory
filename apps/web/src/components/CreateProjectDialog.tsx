import { zodResolver } from "@hookform/resolvers/zod";
import Button from "@mui/material/Button";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogTitle from "@mui/material/DialogTitle";
import { type JSX } from "react";
import { FormProvider, useForm } from "react-hook-form";

import { useCreateProject } from "@/api/generated/controlPlane";
import { FormTextField } from "@/components/FormTextField";
import { MutationError } from "@/components/MutationError";
import {
  ProjectDescriptionInput,
  ProjectNameInput,
  SandboxLimitInput,
} from "@/components/ProjectFieldInputs";
import { projectFieldError, projectSchema } from "@/components/projectSchema";
import { useCacheProject } from "@/components/useCacheProject";

export function CreateProjectDialog({
  onClose,
}: {
  readonly onClose: () => void;
}): JSX.Element {
  const form = useForm({
    resolver: zodResolver(projectSchema, { error: projectFieldError }),
    defaultValues: { name: "", slug: "", description: "", max_sandboxes: 1 },
  });
  const cacheProject = useCacheProject();
  const create = useCreateProject({
    mutation: {
      onSuccess: async (saved) => {
        await cacheProject(saved);
        onClose();
      },
    },
  });
  const submit = form.handleSubmit((data) => {
    create.mutate({ data });
  });

  return (
    <Dialog
      open
      fullWidth
      maxWidth="sm"
      onClose={create.isPending ? undefined : onClose}
    >
      <FormProvider {...form}>
        <form
          noValidate
          onSubmit={(event) => void submit(event)}
          className="flex min-h-0 flex-col"
        >
          <DialogTitle>New project</DialogTitle>
          <DialogContent dividers>
            <fieldset
              disabled={create.isPending}
              className="m-0 flex min-w-0 flex-col gap-2.5 border-0 p-0 pt-1"
            >
              <ProjectNameInput />
              <FormTextField
                required
                name="slug"
                label="Project slug"
                helperText="Permanent identifier. Use lowercase letters, numbers, and internal hyphens."
              />
              <ProjectDescriptionInput minRows={2} />
              <SandboxLimitInput />
              <MutationError mutation={create} />
            </fieldset>
          </DialogContent>
          <DialogActions>
            <Button onClick={onClose} disabled={create.isPending}>
              Cancel
            </Button>
            <Button
              type="submit"
              variant="contained"
              loading={create.isPending}
            >
              Create project
            </Button>
          </DialogActions>
        </form>
      </FormProvider>
    </Dialog>
  );
}
