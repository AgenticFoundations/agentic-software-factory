import AutoAwesomeOutlined from "@mui/icons-material/AutoAwesomeOutlined";
import Close from "@mui/icons-material/Close";
import Send from "@mui/icons-material/Send";
import Avatar from "@mui/material/Avatar";
import IconButton from "@mui/material/IconButton";
import TextField from "@mui/material/TextField";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import type { JSX } from "react";

export function AgentPanel({
  onClose,
}: {
  readonly onClose: () => void;
}): JSX.Element {
  return (
    <aside
      aria-label="Agent chat"
      className="flex h-full w-45 max-w-screen flex-col bg-paper"
    >
      <header className="mt-1.5 flex h-6 shrink-0 items-center gap-1 px-2">
        <Avatar aria-hidden="true" className="size-4">
          <AutoAwesomeOutlined fontSize="small" />
        </Avatar>
        <div className="flex min-w-0 flex-1 items-baseline gap-1">
          <Typography component="h2" variant="subtitle2" noWrap>
            Project manager
          </Typography>
          <Typography variant="caption" color="textSecondary">
            Offline
          </Typography>
        </div>
        <Tooltip title="Hide chat">
          <IconButton size="small" aria-label="Hide chat" onClick={onClose}>
            <Close fontSize="small" />
          </IconButton>
        </Tooltip>
      </header>
      <div
        role="log"
        aria-label="Conversation"
        className="flex flex-1 flex-col items-center justify-center gap-1 overflow-y-auto px-3 text-center"
      >
        <Typography variant="subtitle2">No conversation yet</Typography>
        <Typography variant="body2" color="textSecondary" className="max-w-xs">
          Once the project runtime is running, brief the project manager here
          and it will plan the work with the other agents.
        </Typography>
      </div>
      <div className="flex items-end gap-1 p-2">
        <TextField
          disabled
          multiline
          maxRows={4}
          size="small"
          placeholder="Message the project manager"
          slotProps={{
            htmlInput: { "aria-label": "Message the project manager" },
          }}
          className="flex-1"
        />
        <IconButton disabled aria-label="Send message" color="primary">
          <Send />
        </IconButton>
      </div>
    </aside>
  );
}
