import Check from "@mui/icons-material/Check";
import ContentCopyOutlined from "@mui/icons-material/ContentCopyOutlined";
import ErrorOutlineOutlined from "@mui/icons-material/ErrorOutlineOutlined";
import IconButton from "@mui/material/IconButton";
import Tooltip from "@mui/material/Tooltip";
import { useState, type JSX } from "react";
import { useCopyToClipboard, useTimeout } from "usehooks-ts";

const FEEDBACK_MS = 2000;

// The result shows in the icon itself, so touch screens without hover tooltips see it too.
const results = {
  idle: { title: null, icon: <ContentCopyOutlined fontSize="small" /> },
  copied: {
    title: "Copied",
    icon: <Check fontSize="small" color="success" />,
  },
  failed: {
    title: "Couldn't copy",
    icon: <ErrorOutlineOutlined fontSize="small" color="error" />,
  },
} as const;

export function CopyButton({
  value,
  label,
}: {
  readonly value: string;
  readonly label: string;
}): JSX.Element {
  const [, copy] = useCopyToClipboard();
  const [result, setResult] = useState<keyof typeof results>("idle");
  useTimeout(
    () => {
      setResult("idle");
    },
    result === "idle" ? null : FEEDBACK_MS,
  );
  const action = `Copy ${label}`;
  return (
    <Tooltip title={results[result].title ?? action}>
      <IconButton
        size="small"
        aria-label={action}
        onClick={() => {
          void copy(value).then((copied) => {
            setResult(copied ? "copied" : "failed");
          });
        }}
      >
        {results[result].icon}
      </IconButton>
    </Tooltip>
  );
}
