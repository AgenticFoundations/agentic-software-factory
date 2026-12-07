import Check from "@mui/icons-material/Check";
import ContentCopyOutlined from "@mui/icons-material/ContentCopyOutlined";
import IconButton from "@mui/material/IconButton";
import Tooltip from "@mui/material/Tooltip";
import { useState, type JSX } from "react";

const feedback = { idle: null, copied: "Copied", failed: "Couldn't copy" };

export function CopyButton({
  value,
  label,
}: {
  readonly value: string;
  readonly label: string;
}): JSX.Element {
  const [state, setState] = useState<keyof typeof feedback>("idle");
  const action = `Copy ${label}`;
  async function copy(): Promise<void> {
    try {
      await navigator.clipboard.writeText(value);
      setState("copied");
    } catch {
      setState("failed");
    }
  }
  return (
    <Tooltip
      title={feedback[state] ?? action}
      onClose={() => {
        setState("idle");
      }}
    >
      <IconButton
        size="small"
        aria-label={action}
        onClick={() => {
          void copy();
        }}
      >
        {state === "copied" ? (
          <Check fontSize="small" color="success" />
        ) : (
          <ContentCopyOutlined fontSize="small" />
        )}
      </IconButton>
    </Tooltip>
  );
}
