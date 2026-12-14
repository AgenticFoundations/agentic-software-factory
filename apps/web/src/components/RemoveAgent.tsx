import DeleteOutlined from "@mui/icons-material/DeleteOutlined";
import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogContentText from "@mui/material/DialogContentText";
import DialogTitle from "@mui/material/DialogTitle";
import { useState, useId, type JSX } from "react";

import {
  type Project,
  type ProjectAgent,
  useRemoveProjectAgent,
} from "@/api/generated/controlPlane";
import { ApiError } from "@/api/request";
import { useProjectAgentCallbacks } from "@/components/useProjectAgents";

export function RemoveAgent({
  project,
  agent,
  onRemoved,
}: {
  readonly project: Project;
  readonly agent: ProjectAgent;
  readonly onRemoved?: () => void;
}): JSX.Element {
  const titleId = useId();
  const [open, setOpen] = useState(false);
  const callbacks = useProjectAgentCallbacks(project.id);
  const remove = useRemoveProjectAgent({
    mutation: {
      ...callbacks,
      onSuccess: () => {
        setOpen(false);
        onRemoved?.();
      },
      onError: (error) => {
        // Already gone server-side; close quietly rather than showing a dead error.
        if (!(error instanceof ApiError && error.status === 404)) {
          return;
        }

        setOpen(false);
        onRemoved?.();
      },
    },
  });
  function close(): void {
    setOpen(false);
    if (remove.isError) remove.reset();
  }
  return (
    <>
      <Button
        size="small"
        variant="outlined"
        color="error"
        startIcon={<DeleteOutlined />}
        aria-label={`Remove ${agent.name}`}
        onClick={() => {
          setOpen(true);
        }}
      >
        Remove
      </Button>
      <Dialog
        open={open}
        onClose={remove.isPending ? undefined : close}
        fullWidth
        maxWidth="xs"
        aria-labelledby={titleId}
      >
        <DialogTitle id={titleId}>Remove {agent.name}?</DialogTitle>
        <DialogContent dividers>
          <DialogContentText>
            Removing takes the agent out of the project for good. Its name frees
            up for another agent.
          </DialogContentText>
          {remove.isError && (
            <Alert severity="error" className="mt-2">
              {remove.error.message}
            </Alert>
          )}
        </DialogContent>
        <DialogActions>
          <Button onClick={close} disabled={remove.isPending}>
            Cancel
          </Button>
          <Button
            color="error"
            variant="contained"
            loading={remove.isPending}
            onClick={() => {
              remove.mutate({ projectId: project.id, agentId: agent.id });
            }}
          >
            Remove agent
          </Button>
        </DialogActions>
      </Dialog>
    </>
  );
}
