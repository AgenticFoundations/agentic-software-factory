import ChatBubbleOutlined from "@mui/icons-material/ChatBubbleOutlined";
import Button from "@mui/material/Button";
import Drawer from "@mui/material/Drawer";
import LinearProgress from "@mui/material/LinearProgress";
import Paper from "@mui/material/Paper";
import Tab from "@mui/material/Tab";
import Tabs from "@mui/material/Tabs";
import Typography from "@mui/material/Typography";
import useMediaQuery from "@mui/material/useMediaQuery";
import {
  createLink,
  Outlet,
  useMatchRoute,
  useParams,
} from "@tanstack/react-router";
import { useState, type JSX, type ReactNode } from "react";
import { createPortal } from "react-dom";

import { type Project, useGetProject } from "@/api/generated/controlPlane";
import { AgentPanel } from "@/components/AgentPanel";
import { PageHeading } from "@/components/PageHeading";
import { PortalPage } from "@/components/PortalPage";
import { ProjectBreadcrumb } from "@/components/ProjectBreadcrumb";
import { ProjectStatusChip } from "@/components/ProjectStatusChip";
import { RetryAlert } from "@/components/RetryAlert";
import { useSidePanelSlot } from "@/components/sidePanelSlot";
import { theme } from "@/theme";

const TabLink = createLink(Tab);
const sections = [
  { label: "Overview", to: "/projects/$projectId" },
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
      <Tabs value={current?.to ?? false} aria-label="Project sections">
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

function ProjectHeader({
  projectId,
  project,
}: {
  readonly projectId: string;
  readonly project: Project | undefined;
}): JSX.Element {
  return (
    <div className="flex flex-col gap-1">
      <ProjectBreadcrumb projectId={projectId} />
      <PageHeading
        title={project?.name ?? "Project"}
        badge={project && <ProjectStatusChip status={project.status} />}
      />
      {project && project.description !== "" && (
        <Typography
          variant="body1"
          color="textSecondary"
          className="max-w-prose wrap-anywhere"
        >
          {project.description}
        </Typography>
      )}
    </div>
  );
}

export function ProjectPage(): JSX.Element {
  const { projectId } = useParams({ from: "/projects/$projectId" });
  const query = useGetProject(projectId);
  const sidePanel = useSidePanelSlot();
  // The chat docks beside the content only when both fit next to the sidebar.
  const isWide = useMediaQuery(theme.breakpoints.up("xl"), { noSsr: true });
  const [chatOpen, setChatOpen] = useState(isWide);
  const closeChat = (): void => {
    setChatOpen(false);
  };
  const isChatDocked = isWide && chatOpen;
  return (
    <>
      <PortalPage>
        <ProjectHeader projectId={projectId} project={query.data} />
        {query.isPending && <LinearProgress aria-label="Loading project" />}
        {query.isError && (
          <RetryAlert
            message={query.error.message}
            onRetry={() => void query.refetch()}
          />
        )}
        {query.isSuccess && (
          <>
            <SectionTabs
              projectId={projectId}
              action={
                !isChatDocked && (
                  <Button
                    size="small"
                    startIcon={<ChatBubbleOutlined />}
                    onClick={() => {
                      setChatOpen(true);
                    }}
                  >
                    Chat
                  </Button>
                )
              }
            />
            <Outlet />
          </>
        )}
      </PortalPage>
      {isChatDocked &&
        sidePanel &&
        createPortal(
          <Paper variant="outlined" className="h-full overflow-hidden">
            <AgentPanel onClose={closeChat} />
          </Paper>,
          sidePanel,
        )}
      {!isWide && (
        <Drawer anchor="right" open={chatOpen} onClose={closeChat}>
          <AgentPanel onClose={closeChat} />
        </Drawer>
      )}
    </>
  );
}
