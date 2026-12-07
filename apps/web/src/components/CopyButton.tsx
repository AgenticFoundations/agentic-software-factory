import { useClipboard } from "@mantine/hooks";
import Check from "@mui/icons-material/Check";
import ContentCopyOutlined from "@mui/icons-material/ContentCopyOutlined";
import ErrorOutlineOutlined from "@mui/icons-material/ErrorOutlineOutlined";
import IconButton from "@mui/material/IconButton";
import Tooltip from "@mui/material/Tooltip";
import type { JSX } from "react";

export function CopyButton({
  value,
  label,
}: {
  readonly value: string;
  readonly label: string;
}): JSX.Element {
  const clipboard = useClipboard({ timeout: 2000 });
  const action = `Copy ${label}`;
  // The result shows in the icon itself, so touch screens without hover tooltips see it too.
  let title = action;
  let icon = <ContentCopyOutlined fontSize="small" />;
  if (clipboard.error) {
    title = "Couldn't copy";
    icon = <ErrorOutlineOutlined fontSize="small" color="error" />;
  } else if (clipboard.copied) {
    title = "Copied";
    icon = <Check fontSize="small" color="success" />;
  }
  return (
    <Tooltip title={title}>
      <IconButton
        size="small"
        aria-label={action}
        onClick={() => {
          clipboard.copy(value);
        }}
      >
        {icon}
      </IconButton>
    </Tooltip>
  );
}
