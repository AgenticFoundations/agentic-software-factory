import { zodResolver } from "@hookform/resolvers/zod";
import Button from "@mui/material/Button";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogTitle from "@mui/material/DialogTitle";
import LinearProgress from "@mui/material/LinearProgress";
import MenuItem from "@mui/material/MenuItem";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { type JSX } from "react";
import { Controller, FormProvider, useForm } from "react-hook-form";

import {
  useAddProjectAgent,
  useListAgentDefinitions,
} from "@/api/generated/controlPlane";
import {
  agentFieldError,
  agentNameMaxLength,
  newAgentSchema,
} from "@/components/agentSchema";
import { FormTextField } from "@/components/FormTextField";
import { MutationError } from "@/components/MutationError";
import { RetryAlert } from "@/components/RetryAlert";
import { useProjectAgentSync } from "@/components/useProjectAgentSync";

export function AddAgentDialog({
  projectId,
  onClose,
}: {
  readonly projectId: string;
  readonly onClose: () => void;
}): JSX.Element {
  const catalog = useListAgentDefinitions();
  const form = useForm({
    resolver: zodResolver(newAgentSchema, { error: agentFieldError }),
    defaultValues: { agent_key: "", name: "" },
  });
  const callbacks = useProjectAgentSync(projectId);
  const add = useAddProjectAgent({
    mutation: {
      ...callbacks,
      onSuccess: () => {
        onClose();
      },
    },
  });
  const submit = form.handleSubmit((values) => {
    add.mutate({ projectId, data: values });
  });

  return (
    <Dialog
      open
      fullWidth
      maxWidth="xs"
      onClose={add.isPending ? undefined : onClose}
    >
      <FormProvider {...form}>
        <form
          noValidate
          onSubmit={(event) => void submit(event)}
          className="flex min-h-0 flex-col"
        >
          <DialogTitle>Add an agent</DialogTitle>
          <DialogContent dividers>
            {catalog.isPending && (
              <LinearProgress aria-label="Loading agent catalog" />
            )}
            {catalog.isError && (
              <RetryAlert
                message={catalog.error.message}
                onRetry={() => void catalog.refetch()}
              />
            )}
            {catalog.data && (
              <fieldset
                disabled={add.isPending}
                className="m-0 flex min-w-0 flex-col gap-2.5 border-0 p-0 pt-1"
              >
                <Controller
                  name="agent_key"
                  control={form.control}
                  render={({ field, fieldState }) => {
                    const selected = catalog.data.items.find(
                      (definition) => definition.key === field.value,
                    );
                    return (
                      <>
                        <TextField
                          {...field}
                          select
                          required
                          label="Agent"
                          fullWidth
                          error={fieldState.invalid}
                          helperText={fieldState.error?.message}
                        >
                          {catalog.data.items.map((definition) => (
                            <MenuItem
                              key={definition.key}
                              value={definition.key}
                            >
                              {definition.name}
                            </MenuItem>
                          ))}
                        </TextField>
                        {selected && (
                          <Typography variant="caption" color="textSecondary">
                            {selected.description}
                          </Typography>
                        )}
                      </>
                    );
                  }}
                />
                <FormTextField
                  name="name"
                  label="Name"
                  helperText="Optional. Left blank, the agent gets a unique name automatically."
                  slotProps={{
                    htmlInput: {
                      maxLength: agentNameMaxLength,
                    },
                  }}
                />
                <MutationError mutation={add} />
              </fieldset>
            )}
          </DialogContent>
          <DialogActions>
            <Button onClick={onClose} disabled={add.isPending}>
              Cancel
            </Button>
            <Button
              type="submit"
              variant="contained"
              disabled={catalog.isPending || catalog.isError}
              loading={add.isPending}
            >
              Add agent
            </Button>
          </DialogActions>
        </form>
      </FormProvider>
    </Dialog>
  );
}
