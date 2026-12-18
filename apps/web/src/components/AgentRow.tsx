import TableRow from "@mui/material/TableRow";
import type { JSX, ReactNode } from "react";

import { AgentAvatar } from "@/components/AgentAvatar";
import { NameCell, NameCellSecondary } from "@/components/NameCell";

export function AgentRow({
  name,
  agentKey,
  children,
}: {
  readonly name: string;
  readonly agentKey: string;
  readonly children?: ReactNode;
}): JSX.Element {
  return (
    <TableRow hover className="relative">
      <NameCell
        avatar={<AgentAvatar />}
        link={{ to: "/agents/$agentKey", params: { agentKey } }}
        name={name}
      >
        <NameCellSecondary>{agentKey}</NameCellSecondary>
      </NameCell>
      {children}
    </TableRow>
  );
}
