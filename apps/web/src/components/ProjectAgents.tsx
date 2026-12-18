import Add from "@mui/icons-material/Add";
import Button from "@mui/material/Button";
import LinearProgress from "@mui/material/LinearProgress";
import Paper from "@mui/material/Paper";
import Table from "@mui/material/Table";
import TableBody from "@mui/material/TableBody";
import TableCell from "@mui/material/TableCell";
import TableHead from "@mui/material/TableHead";
import TableRow from "@mui/material/TableRow";
import Typography from "@mui/material/Typography";
import { useId, useRef, useState, type JSX } from "react";

import { useListProjectAgents } from "@/api/generated/controlPlane";
import { AddAgentDialog } from "@/components/AddAgentDialog";
import { AgentAvatar } from "@/components/AgentAvatar";
import { AgentRow } from "@/components/AgentRow";
import { EmptyState } from "@/components/EmptyState";
import { isProjectEditable } from "@/components/projectEditable";
import { RemoveAgent } from "@/components/RemoveAgent";
import { RetryAlert } from "@/components/RetryAlert";
import { useCurrentProject } from "@/components/useCurrentProject";

// The server caps projects at 20 agents, so the largest page shows them all.
const allAgentsParameters = { limit: 100 };

function AgentList({
  projectId,
  canEdit,
  onRemoved,
}: {
  readonly projectId: string;
  readonly canEdit: boolean;
  readonly onRemoved: () => void;
}): JSX.Element {
  const agents = useListProjectAgents(projectId, allAgentsParameters);
  if (agents.isPending) return <LinearProgress aria-label="Loading agents" />;
  if (agents.isError)
    return (
      <RetryAlert
        message={agents.error.message}
        onRetry={() => void agents.refetch()}
      />
    );
  const items = agents.data.items;
  if (items.length === 0)
    return (
      <Paper variant="outlined" className="overflow-hidden">
        <EmptyState
          avatar={<AgentAvatar />}
          title="No agents yet"
          headingLevel="h3"
        >
          {canEdit
            ? "Add an agent from the catalog to start putting it to work on this project."
            : "This project can no longer take agents."}
        </EmptyState>
      </Paper>
    );
  return (
    <Paper variant="outlined" className="overflow-hidden">
      <Table aria-label="Project agents" className="table-fixed">
        <TableHead>
          <TableRow>
            <TableCell>Agent</TableCell>
            {canEdit && (
              <TableCell className="w-15 sm:w-20">
                <span className="sr-only">Actions</span>
              </TableCell>
            )}
          </TableRow>
        </TableHead>
        <TableBody>
          {items.map((agent) => (
            <AgentRow
              key={agent.id}
              name={agent.name}
              agentKey={agent.agent_key}
            >
              {canEdit && (
                <TableCell>
                  <RemoveAgent
                    projectId={projectId}
                    agent={agent}
                    onRemoved={onRemoved}
                  />
                </TableCell>
              )}
            </AgentRow>
          ))}
        </TableBody>
      </Table>
    </Paper>
  );
}

export function ProjectAgents(): JSX.Element {
  const project = useCurrentProject();
  const canEdit = isProjectEditable(project);
  const [adding, setAdding] = useState(false);
  const agentsHeadingId = useId();
  const headingRef = useRef<HTMLHeadingElement>(null);
  return (
    <section
      aria-labelledby={agentsHeadingId}
      className="flex flex-col gap-1.5"
    >
      <div className="flex items-center justify-between gap-2">
        <Typography
          id={agentsHeadingId}
          ref={headingRef}
          component="h2"
          variant="subtitle1"
          tabIndex={-1}
        >
          Agents
        </Typography>
        {canEdit && (
          <Button
            size="small"
            startIcon={<Add />}
            onClick={() => {
              setAdding(true);
            }}
          >
            Add agent
          </Button>
        )}
      </div>
      <AgentList
        projectId={project.id}
        canEdit={canEdit}
        // The removed row's button is gone with it, so focus moves to a stable spot.
        onRemoved={() => {
          headingRef.current?.focus();
        }}
      />
      {adding && (
        <AddAgentDialog
          projectId={project.id}
          onClose={() => {
            setAdding(false);
          }}
        />
      )}
    </section>
  );
}
