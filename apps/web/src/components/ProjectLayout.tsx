import ChatBubbleOutlined from "@mui/icons-material/ChatBubbleOutlined";
import Alert from "@mui/material/Alert";
import Button from "@mui/material/Button";
import Drawer from "@mui/material/Drawer";
import Paper from "@mui/material/Paper";
import Tab from "@mui/material/Tab";
import Tabs from "@mui/material/Tabs";
import Typography from "@mui/material/Typography";
import useMediaQuery from "@mui/material/useMediaQuery";
import { createLink, Outlet, useMatchRoute } from "@tanstack/react-router";
import { useState, type JSX, type ReactNode } from "react";

import { AgentPanel } from "@/components/AgentPanel";
import { AppBreadcrumb } from "@/components/AppBreadcrumb";
import { PageHeading } from "@/components/PageHeading";
import { PageSurface } from "@/components/PageSurface";
import { ProjectStateChip } from "@/components/ProjectStateChip";
import { ProjectSwitcher } from "@/components/ProjectSwitcher";
import { useCurrentProject } from "@/components/useCurrentProject";
import { theme } from "@/theme";

const TabLink = createLink(Tab);
const sections = [
  { label: "Overview", to: "/projects/$projectId" },
  { label: "Board", to: "/projects/$projectId/board" },
  { label: "Timeline", to: "/projects/$projectId/timeline" },
  { label: "Settings", to: "/projects/$projectId/settings" },
] as const;

function SectionTabs({
  projectId,
  action,
}: {
  readonly projectId: string;
  readonly action: ReactNode;
}): JSX.Element {
  const matchRoute = useMatchRoute();
  const current = sections.find(
    ({ to }) => matchRoute({ to, params: { projectId } }) !== false,
  );
  return (
    <div className="flex items-center justify-between gap-2 border-b border-divider">
      <Tabs
        value={current?.to ?? false}
        aria-label="Project sections"
        variant="scrollable"
        scrollButtons="auto"
        allowScrollButtonsMobile
        className="min-w-0"
      >
        {sections.map(({ label, to }) => (
          <TabLink
            key={to}
            value={to}
            label={label}
            to={to}
            params={{ projectId }}
          />
        ))}
      </Tabs>
      {action}
    </div>
  );
}

function ChatButton({
  onClick,
}: {
  readonly onClick: () => void;
}): JSX.Element {
  return (
    <Button size="small" startIcon={<ChatBubbleOutlined />} onClick={onClick}>
      Chat
    </Button>
  );
}

// Owns its open state, so leaving the narrow layout discards it and the drawer never reopens on its own.
function ChatDrawerButton(): JSX.Element {
  const [open, setOpen] = useState(false);
  const close = (): void => {
    setOpen(false);
  };
  return (
    <>
      <ChatButton
        onClick={() => {
          setOpen(true);
        }}
      />
      <Drawer anchor="right" open={open} onClose={close}>
        <AgentPanel onClose={close} />
      </Drawer>
    </>
  );
}

export function ProjectLayout(): JSX.Element {
  const project = useCurrentProject();
  // The chat docks beside the content only when both fit next to the sidebar.
  const isWide = useMediaQuery(theme.breakpoints.up("xl"));
  const [isDockHidden, setIsDockHidden] = useState(false);
  const isDocked = isWide && !isDockHidden;
  let chatAction: ReactNode = null;
  if (!isWide) chatAction = <ChatDrawerButton />;
  else if (isDockHidden)
    chatAction = (
      <ChatButton
        onClick={() => {
          setIsDockHidden(false);
        }}
      />
    );
  return (
    <>
      <PageSurface>
        <div className="flex flex-col gap-1">
          <AppBreadcrumb root={{ label: "Projects", to: "/projects" }}>
            <ProjectSwitcher />
          </AppBreadcrumb>
          <PageHeading
            title={project.name}
            badge={<ProjectStateChip state={project.state} />}
          />
          {project.description !== "" && (
            <Typography
              variant="body1"
              color="textSecondary"
              className="max-w-prose wrap-anywhere"
            >
              {project.description}
            </Typography>
          )}
        </div>
        {project.state_reason !== null && (
          <Alert severity="warning" className="wrap-anywhere">
            {project.state_reason} ASF retries automatically.
          </Alert>
        )}
        <SectionTabs projectId={project.id} action={chatAction} />
        <Outlet />
      </PageSurface>
      {isDocked && (
        <Paper variant="outlined" className="shrink-0 overflow-hidden">
          <AgentPanel
            onClose={() => {
              setIsDockHidden(true);
            }}
          />
        </Paper>
      )}
    </>
  );
}
