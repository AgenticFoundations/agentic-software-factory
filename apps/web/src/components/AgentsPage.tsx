import Paper from "@mui/material/Paper";
import Table from "@mui/material/Table";
import TableBody from "@mui/material/TableBody";
import TableCell from "@mui/material/TableCell";
import TableHead from "@mui/material/TableHead";
import TableRow from "@mui/material/TableRow";
import Typography from "@mui/material/Typography";
import type { JSX } from "react";

import { useListAgentDefinitionsSuspense } from "@/api/generated/controlPlane";
import { AgentAvatar } from "@/components/AgentAvatar";
import { AgentRow } from "@/components/AgentRow";
import { EmptyState } from "@/components/EmptyState";
import { PageHeading } from "@/components/PageHeading";
import { PageSurface } from "@/components/PageSurface";

export function AgentsPage(): JSX.Element {
  const { data } = useListAgentDefinitionsSuspense();
  return (
    <PageSurface>
      <PageHeading title="Agents" />
      <Paper variant="outlined" className="overflow-hidden">
        {data.items.length === 0 ? (
          <EmptyState avatar={<AgentAvatar />} title="No agents yet">
            Agent definitions appear here once the control plane publishes one.
          </EmptyState>
        ) : (
          <Table aria-label="Agent definitions" className="table-fixed">
            <TableHead>
              <TableRow>
                <TableCell>Agent</TableCell>
                <TableCell>What it does</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {data.items.map((definition) => (
                <AgentRow
                  key={definition.key}
                  name={definition.name}
                  agentKey={definition.key}
                >
                  <TableCell>
                    <Typography
                      variant="body2"
                      className="max-w-prose wrap-anywhere"
                    >
                      {definition.description}
                    </Typography>
                  </TableCell>
                </AgentRow>
              ))}
            </TableBody>
          </Table>
        )}
      </Paper>
    </PageSurface>
  );
}
