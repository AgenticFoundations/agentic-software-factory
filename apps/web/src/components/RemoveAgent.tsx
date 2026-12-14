import DeleteOutlined from "@mui/icons-material/DeleteOutlined";
import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import Dialog from "@mui/material/Dialog";
import DialogActions from "@mui/material/DialogActions";
import DialogContent from "@mui/material/DialogContent";
import DialogContentText from "@mui/material/DialogContentText";
import DialogTitle from "@mui/material/DialogTitle";
import { useId, type JSX } from "react";

import {
  type Project,
  type ProjectAgent,
  useRemoveProjectAgent,
} from "@/api/generated/controlPlane";
import { useProjectAgentCallbacks } from "@/components/useProjectAgents";

export function RemoveAgentDialog({
  project,
  agent,
  onClose,
}: {
  readonly project: Project;
  readonly agent: ProjectAgent;
  readonly onClose: () => void;
}): JSX.Element {
  const titleId = useId();
  const callbacks = useProjectAgentCallbacks(project.id);
  const remove = useRemoveProjectAgent({
    mutation: {
      ...callbacks,
      onSuccess: () => {
        callbacks.onSuccess();
        onClose();
      },
    },
  });
  return (
    <Dialog
      open
      fullWidth
      maxWidth="xs"
      aria-labelledby={titleId}
      onClose={remove.isPending ? undefined : onClose}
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
        <Button onClick={onClose} disabled={remove.isPending}>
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
  );
}

export function RemoveAgentButton({
  agent,
  onRemove,
}: {
  readonly agent: ProjectAgent;
  readonly onRemove: (agent: ProjectAgent) => void;
}): JSX.Element {
  return (
    <Button
      size="small"
      color="error"
      startIcon={<DeleteOutlined />}
      onClick={() => {
        onRemove(agent);
      }}
    >
      Remove
    </Button>
  );
}
