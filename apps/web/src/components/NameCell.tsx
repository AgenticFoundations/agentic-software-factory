import Avatar from "@mui/material/Avatar";
import TableCell from "@mui/material/TableCell";
import Typography from "@mui/material/Typography";
import type { JSX, ReactNode } from "react";

import { AppLink } from "@/components/AppLink";

// The literal `to` path discriminates which `params` shape belongs with it.
type RowLink =
  | { to: "/projects/$projectId"; params: { projectId: string } }
  | { to: "/agents/$agentKey"; params: { agentKey: string } };

// The name link spans the whole cell so any part of the row is clickable.
export function NameCell({
  avatar,
  link,
  name,
  children,
}: {
  readonly avatar: ReactNode;
  readonly link: RowLink;
  readonly name: string;
  readonly children: ReactNode;
}): JSX.Element {
  return (
    <TableCell component="th" scope="row">
      <div className="flex min-w-0 items-center gap-1.5">
        {avatar}
        <div className="min-w-0">
          <AppLink
            to={link.to}
            params={link.params}
            variant="subtitle1"
            color="inherit"
            underline="hover"
            className="block truncate after:absolute after:inset-0"
            title={name}
          >
            {name}
          </AppLink>
          {children}
        </div>
      </div>
    </TableCell>
  );
}

export function NameCellInitials({
  name,
}: {
  readonly name: string;
}): JSX.Element {
  return (
    <Avatar aria-hidden="true" variant="rounded">
      {name.trim().slice(0, 2).toLocaleUpperCase()}
    </Avatar>
  );
}

export function NameCellSecondary({
  children,
}: {
  readonly children: ReactNode;
}): JSX.Element {
  return (
    <Typography
      variant="body2"
      color="textSecondary"
      className="block truncate"
    >
      {children}
    </Typography>
  );
}
