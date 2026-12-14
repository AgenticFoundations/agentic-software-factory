import MuiLink from "@mui/material/Link";
import TableCell from "@mui/material/TableCell";
import Typography from "@mui/material/Typography";
import { createLink } from "@tanstack/react-router";
import type { JSX } from "react";

import { AgentAvatar } from "@/components/AgentAvatar";

const AgentLink = createLink(MuiLink);

export function AgentRow({
  name,
  agentKey,
}: {
  readonly name: string;
  readonly agentKey: string;
}): JSX.Element {
  return (
    <TableCell component="th" scope="row">
      <div className="flex min-w-0 items-center gap-1.5">
        <AgentAvatar />
        <div className="min-w-0">
          <AgentLink
            to="/agents/$agentKey"
            params={{ agentKey }}
            variant="subtitle1"
            color="inherit"
            underline="hover"
            className="block truncate after:absolute after:inset-0"
            title={name}
          >
            {name}
          </AgentLink>
          <Typography
            variant="body2"
            color="textSecondary"
            className="block truncate"
          >
            {agentKey}
          </Typography>
        </div>
      </div>
    </TableCell>
  );
}
