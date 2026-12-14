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
import { type UseQueryResult } from "@tanstack/react-query";
import { useRef, useState, type JSX } from "react";

import {
  type ListProjectAgentsQueryError,
  type Project,
  type ProjectAgentList,
  useListProjectAgents,
} from "@/api/generated/controlPlane";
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
  agents,
  project,
  canEdit,
  onRemoved,
}: {
  readonly agents: UseQueryResult<
    ProjectAgentList,
    ListProjectAgentsQueryError
  >;
  readonly project: Project;
  readonly canEdit: boolean;
  readonly onRemoved: () => void;
}): JSX.Element {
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
                    project={project}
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
  const agents = useListProjectAgents(project.id, allAgentsParameters);
  const [adding, setAdding] = useState(false);
  const headingRef = useRef<HTMLHeadingElement>(null);
  return (
    <section aria-labelledby="agents-heading" className="flex flex-col gap-1.5">
      <div className="flex items-center justify-between gap-2">
        <Typography
          id="agents-heading"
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
        agents={agents}
        project={project}
        canEdit={canEdit}
        // The removed row's button is gone with it, so focus moves to a stable spot.
        onRemoved={() => {
          headingRef.current?.focus();
        }}
      />
      {adding && (
        <AddAgentDialog
          project={project}
          onClose={() => {
            setAdding(false);
          }}
        />
      )}
    </section>
  );
}
