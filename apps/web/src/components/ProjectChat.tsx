import ForumOutlined from "@mui/icons-material/ForumOutlined";
import Paper from "@mui/material/Paper";
import Typography from "@mui/material/Typography";
import type { JSX } from "react";

export function ProjectChat(): JSX.Element {
  return (
    <section aria-labelledby="chat-heading" className="flex flex-col gap-2">
      <Typography component="h2" id="chat-heading" variant="h5">
        Chat
      </Typography>
      <Paper variant="outlined" className="flex items-center gap-2 p-3 sm:p-4">
        <ForumOutlined color="secondary" />
        <Typography color="textSecondary">
          Project chat is unavailable in this version.
        </Typography>
      </Paper>
    </section>
  );
}
