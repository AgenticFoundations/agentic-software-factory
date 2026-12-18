import DeleteOutlined from "@mui/icons-material/DeleteOutlined";
import Button from "@mui/material/Button";
import { useState, type JSX } from "react";

import {
  type ProjectAgent,
  useRemoveProjectAgent,
} from "@/api/generated/controlPlane";
import { ApiError } from "@/api/request";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { MutationError } from "@/components/MutationError";
import { useProjectAgentSync } from "@/components/useProjectAgentSync";

export function RemoveAgent({
  projectId,
  agent,
  onRemoved,
}: {
  readonly projectId: string;
  readonly agent: ProjectAgent;
  readonly onRemoved: () => void;
}): JSX.Element {
  const [open, setOpen] = useState(false);
  const callbacks = useProjectAgentSync(projectId);
  const remove = useRemoveProjectAgent({
    mutation: {
      ...callbacks,
      onSuccess: () => {
        setOpen(false);
        onRemoved();
      },
      onError: (error) => {
        // Already gone server-side; close quietly rather than showing a dead error.
        if (!(error instanceof ApiError && error.status === 404)) {
          return;
        }

        setOpen(false);
        onRemoved();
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
      <ConfirmDialog
        open={open}
        title={`Remove ${agent.name}?`}
        description="Removing takes the agent out of the project for good. Its name frees up for another agent."
        confirmLabel="Remove agent"
        confirmColor="error"
        isPending={remove.isPending}
        onConfirm={() => {
          remove.mutate({ projectId, agentId: agent.id });
        }}
        onClose={close}
      >
        <MutationError mutation={remove} className="mt-2" />
      </ConfirmDialog>
    </>
  );
}
