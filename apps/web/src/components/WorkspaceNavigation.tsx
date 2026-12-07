import ChatBubbleOutlined from "@mui/icons-material/ChatBubbleOutlined";
import ChevronLeft from "@mui/icons-material/ChevronLeft";
import ChevronRight from "@mui/icons-material/ChevronRight";
import Close from "@mui/icons-material/Close";
import Menu from "@mui/icons-material/Menu";
import Tune from "@mui/icons-material/Tune";
import Drawer from "@mui/material/Drawer";
import IconButton from "@mui/material/IconButton";
import ListItemButton from "@mui/material/ListItemButton";
import Toolbar from "@mui/material/Toolbar";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import { createLink } from "@tanstack/react-router";
import { useId, useState, type JSX } from "react";

interface WorkspaceIdentity {
  readonly projectId: string;
  readonly projectName: string;
}

const NavLink = createLink(ListItemButton);
const destinations = [
  {
    label: "Chat",
    to: "/projects/$projectId",
    icon: <ChatBubbleOutlined fontSize="small" />,
  },
  {
    label: "Configuration",
    to: "/projects/$projectId/settings",
    icon: <Tune fontSize="small" />,
  },
] as const;

function NavigationLinks({
  projectId,
  compact = false,
  onNavigate,
}: Pick<WorkspaceIdentity, "projectId"> & {
  readonly compact?: boolean;
  readonly onNavigate?: () => void;
}): JSX.Element {
  return (
    <nav aria-label="Project workspace" className="flex flex-col gap-0.5 px-1">
      {destinations.map(({ label, to, icon }) => (
        <Tooltip key={to} title={compact ? label : ""} placement="right">
          <NavLink
            to={to}
            params={{ projectId }}
            aria-label={label}
            activeOptions={{ exact: true }}
            activeProps={{ selected: true }}
            onClick={onNavigate}
            className="gap-1.5 px-1 py-1"
          >
            {icon}
            {!compact && label}
          </NavLink>
        </Tooltip>
      ))}
    </nav>
  );
}

export function DesktopNavigation({
  projectId,
}: Pick<WorkspaceIdentity, "projectId">): JSX.Element {
  const [compact, setCompact] = useState(false);
  const navId = useId();
  const label = compact ? "Expand sidebar" : "Collapse sidebar";
  return (
    <aside
      aria-label="Workspace sidebar"
      className={`flex shrink-0 flex-col overflow-y-auto border-r border-divider bg-paper py-1 ${compact ? "w-8" : "w-26"}`}
    >
      <div id={navId}>
        <NavigationLinks projectId={projectId} compact={compact} />
      </div>
      <div className="mt-auto flex justify-center px-1">
        <Tooltip title={label} placement="right">
          <IconButton
            aria-label={label}
            aria-expanded={!compact}
            aria-controls={navId}
            onClick={() => {
              setCompact(!compact);
            }}
          >
            {compact ? <ChevronRight /> : <ChevronLeft />}
          </IconButton>
        </Tooltip>
      </div>
    </aside>
  );
}

export function MobileNavigation({
  projectId,
  projectName,
}: WorkspaceIdentity): JSX.Element {
  const [open, setOpen] = useState(false);
  const navId = useId();
  const close = (): void => {
    setOpen(false);
  };
  return (
    <>
      <IconButton
        aria-label="Open workspace menu"
        aria-expanded={open}
        aria-controls={open ? navId : undefined}
        onClick={() => {
          setOpen(true);
        }}
      >
        <Menu />
      </IconButton>
      <Drawer
        open={open}
        onClose={close}
        slotProps={{ paper: { id: navId, "aria-label": "Workspace menu" } }}
      >
        <div className="w-26 max-w-screen">
          <Toolbar className="gap-1">
            <Typography variant="subtitle1" className="min-w-0 flex-1 truncate">
              {projectName}
            </Typography>
            <IconButton aria-label="Close workspace menu" onClick={close}>
              <Close />
            </IconButton>
          </Toolbar>
          <NavigationLinks projectId={projectId} onNavigate={close} />
        </div>
      </Drawer>
    </>
  );
}
