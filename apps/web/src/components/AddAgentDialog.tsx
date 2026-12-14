import { zodResolver } from "@hookform/resolvers/zod";
import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogTitle from "@mui/material/DialogTitle";
import LinearProgress from "@mui/material/LinearProgress";
import MenuItem from "@mui/material/MenuItem";
import TextField from "@mui/material/TextField";
import Typography from "@mui/material/Typography";
import { useId, type JSX } from "react";
import { Controller, FormProvider, useForm } from "react-hook-form";
import { z } from "zod";

import {
  type Project,
  useAddProjectAgent,
  useListAgentDefinitions,
} from "@/api/generated/controlPlane";
import * as agentApi from "@/api/generated/controlPlane.zod";
import { FormTextField } from "@/components/FormTextField";
import { RetryAlert } from "@/components/RetryAlert";
import { useProjectAgentCallbacks } from "@/components/useProjectAgents";

const newAgentSchema = agentApi.AddProjectAgentBody.extend({
  // The API keeps surrounding whitespace, so trim here; a blank name means "use the default".
  name: z.preprocess((value) => {
    if (typeof value !== "string") return value;
    const trimmed = value.trim();
    return trimmed === "" ? null : trimmed;
  }, agentApi.AddProjectAgentBody.shape.name),
});

// Turns the generated schema's constraint failures into messages; the limits themselves come from the API.
function agentFieldError(issue: z.core.$ZodRawIssue): string | undefined {
  if (issue.code === "invalid_format")
    // Zod reports a regex check's pattern as the regex literal, slashes included.
    return issue.pattern === String(agentApi.addProjectAgentBodyAgentKeyRegExp)
      ? "Pick an agent to add."
      : "Remove control characters from the name.";
  if (issue.code === "too_big" && issue.origin === "string")
    return `Use at most ${String(issue.maximum)} characters.`;
  return undefined;
}

export function AddAgentDialog({
  project,
  onClose,
}: {
  readonly project: Project;
  readonly onClose: () => void;
}): JSX.Element {
  const titleId = useId();
  const catalog = useListAgentDefinitions();
  const form = useForm({
    resolver: zodResolver(newAgentSchema, { error: agentFieldError }),
    defaultValues: { agent_key: "", name: "" },
  });
  const callbacks = useProjectAgentCallbacks(project.id);
  const add = useAddProjectAgent({
    mutation: {
      ...callbacks,
      onSuccess: () => {
        callbacks.onSuccess();
        onClose();
      },
    },
  });
  const submit = form.handleSubmit((values) => {
    add.mutate({ projectId: project.id, data: values });
  });

  return (
    <Dialog
      open
      fullWidth
      maxWidth="xs"
      aria-labelledby={titleId}
      onClose={add.isPending ? undefined : onClose}
    >
      <FormProvider {...form}>
        <form
          noValidate
          onSubmit={(event) => void submit(event)}
          className="flex min-h-0 flex-col"
        >
          <DialogTitle id={titleId}>Add an agent</DialogTitle>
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
                      maxLength: agentApi.addProjectAgentBodyNameOneMax,
                    },
                  }}
                />
                {add.isError && (
                  <Alert severity="error">{add.error.message}</Alert>
                )}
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
