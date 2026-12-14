import SmartToyOutlined from "@mui/icons-material/SmartToyOutlined";
import Avatar from "@mui/material/Avatar";
import type { JSX } from "react";

// A circular avatar always marks an agent.
export function AgentAvatar({
  className,
}: {
  readonly className?: string;
}): JSX.Element {
  return (
    <Avatar aria-hidden="true" variant="circular" className={className}>
      <SmartToyOutlined fontSize="small" />
    </Avatar>
  );
}
