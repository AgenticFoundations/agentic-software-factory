import SmartToyOutlined from "@mui/icons-material/SmartToyOutlined";
import Avatar from "@mui/material/Avatar";
import LinearProgress from "@mui/material/LinearProgress";
import MuiLink from "@mui/material/Link";
import Paper from "@mui/material/Paper";
import Table from "@mui/material/Table";
import TableBody from "@mui/material/TableBody";
import TableCell from "@mui/material/TableCell";
import TableHead from "@mui/material/TableHead";
import TableRow from "@mui/material/TableRow";
import Typography from "@mui/material/Typography";
import { createLink } from "@tanstack/react-router";
import type { JSX } from "react";

import { useListAgentDefinitions } from "@/api/generated/controlPlane";
import { PageHeading } from "@/components/PageHeading";
import { PageSurface } from "@/components/PageSurface";
import { RetryAlert } from "@/components/RetryAlert";

const AgentLink = createLink(MuiLink);

export function AgentsPage(): JSX.Element {
  const catalog = useListAgentDefinitions();
  return (
    <PageSurface>
      <PageHeading title="Agents" />
      {catalog.isPending && <LinearProgress aria-label="Loading agents" />}
      {catalog.isError && (
        <RetryAlert
          message={catalog.error.message}
          onRetry={() => void catalog.refetch()}
        />
      )}
      {catalog.data && (
        <Paper variant="outlined" className="overflow-hidden">
          <Table aria-label="Agent definitions" className="table-fixed">
            <TableHead>
              <TableRow>
                <TableCell>Agent</TableCell>
                <TableCell>What it does</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {catalog.data.items.map((definition) => (
                <TableRow key={definition.key} hover className="relative">
                  <TableCell component="th" scope="row">
                    <div className="flex min-w-0 items-center gap-1.5">
                      <Avatar aria-hidden="true" variant="circular">
                        <SmartToyOutlined />
                      </Avatar>
                      <div className="min-w-0">
                        <AgentLink
                          to="/agents/$agentKey"
                          params={{ agentKey: definition.key }}
                          variant="subtitle1"
                          color="inherit"
                          underline="hover"
                          className="block truncate after:absolute after:inset-0"
                          title={definition.name}
                        >
                          {definition.name}
                        </AgentLink>
                        <Typography
                          variant="body2"
                          color="textSecondary"
                          className="block truncate"
                        >
                          {definition.key}
                        </Typography>
                      </div>
                    </div>
                  </TableCell>
                  <TableCell>
                    <Typography
                      variant="body2"
                      className="max-w-prose wrap-anywhere"
                    >
                      {definition.description}
                    </Typography>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </Paper>
      )}
    </PageSurface>
  );
}
