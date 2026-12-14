import { useLocalStorage } from "@mantine/hooks";
import Close from "@mui/icons-material/Close";
import FolderOutlined from "@mui/icons-material/FolderOutlined";
import KeyboardDoubleArrowLeft from "@mui/icons-material/KeyboardDoubleArrowLeft";
import KeyboardDoubleArrowRight from "@mui/icons-material/KeyboardDoubleArrowRight";
import Menu from "@mui/icons-material/Menu";
import SmartToyOutlined from "@mui/icons-material/SmartToyOutlined";
import Drawer from "@mui/material/Drawer";
import IconButton from "@mui/material/IconButton";
import ListItemButton from "@mui/material/ListItemButton";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import { createLink } from "@tanstack/react-router";
import { useId, useState, type JSX } from "react";
import { useHotkeys } from "react-hotkeys-hook";

const NavLink = createLink(ListItemButton);
const sections = [
  {
    title: "Workspace",
    items: [
      {
        label: "Projects",
        to: "/projects",
        icon: <FolderOutlined fontSize="small" />,
      },
      {
        label: "Agents",
        to: "/agents",
        icon: <SmartToyOutlined fontSize="small" />,
      },
    ],
  },
] as const;

const TOGGLE_KEY = "[";

function NavigationLinks({
  collapsed,
  onNavigate,
}: {
  readonly collapsed: boolean;
  readonly onNavigate?: () => void;
}): JSX.Element {
  return (
    <nav aria-label="Main" className="flex flex-col gap-3">
      {sections.map(({ title, items }) => (
        <div
          key={title}
          role="group"
          aria-label={title}
          className="flex flex-col gap-0.5"
        >
          {!collapsed && (
            <Typography
              variant="overline"
              color="textSecondary"
              className="mt-px mb-1 flex h-3 items-center px-1"
            >
              {title}
            </Typography>
          )}
          {items.map(({ label, to, icon }) => (
            <Tooltip key={to} title={collapsed ? label : ""} placement="right">
              <NavLink
                to={to}
                aria-label={label}
                activeProps={{ selected: true }}
                onClick={onNavigate}
                className={`gap-1.5 py-1 ${collapsed ? "justify-center px-0" : "px-2"}`}
              >
                {icon}
                {!collapsed && label}
              </NavLink>
            </Tooltip>
          ))}
        </div>
      ))}
    </nav>
  );
}

export function Sidebar(): JSX.Element {
  const [collapsed, setCollapsed] = useLocalStorage({
    key: "asf.sidebar.collapsed",
    defaultValue: false,
    // Read on first render; reading in an effect would flash the expanded sidebar before collapsing.
    getInitialValueInEffect: false,
  });
  const toggle = (): void => {
    setCollapsed((current) => !current);
  };
  useHotkeys(TOGGLE_KEY, toggle, {
    // Matches the typed character, so layouts that need AltGr for "[" work too.
    useKey: true,
    ignoreModifiers: true,
    // Leaves ⌘[ (browser back) alone, doesn't flicker while held, and doesn't act behind an open dialog.
    ignoreEventWhen: (event) =>
      event.metaKey ||
      event.repeat ||
      (event.target instanceof Element &&
        event.target.closest('[role="dialog"]') !== null),
    preventDefault: true,
  });
  const label = collapsed ? "Expand sidebar" : "Collapse sidebar";
  return (
    <aside
      aria-label="Sidebar"
      className={`flex shrink-0 flex-col gap-1 pt-3 pr-1 pb-2 pl-2 ${collapsed ? "w-8" : "w-34"}`}
    >
      <div className="flex-1 overflow-y-auto">
        <NavigationLinks collapsed={collapsed} />
      </div>
      <div className={`flex ${collapsed ? "justify-center" : "justify-end"}`}>
        <Tooltip title={`${label} (${TOGGLE_KEY})`} placement="right">
          <IconButton
            size="small"
            aria-label={label}
            aria-expanded={!collapsed}
            aria-keyshortcuts={TOGGLE_KEY}
            onClick={toggle}
          >
            {collapsed ? (
              <KeyboardDoubleArrowRight fontSize="small" />
            ) : (
              <KeyboardDoubleArrowLeft fontSize="small" />
            )}
          </IconButton>
        </Tooltip>
      </div>
    </aside>
  );
}

export function MobileSidebar(): JSX.Element {
  const [open, setOpen] = useState(false);
  const drawerId = useId();
  const close = (): void => {
    setOpen(false);
  };
  return (
    <>
      <IconButton
        aria-label="Open menu"
        aria-expanded={open}
        aria-controls={open ? drawerId : undefined}
        onClick={() => {
          setOpen(true);
        }}
      >
        <Menu />
      </IconButton>
      <Drawer
        open={open}
        onClose={close}
        slotProps={{ paper: { id: drawerId, "aria-label": "Menu" } }}
      >
        <div className="flex h-full w-34 max-w-screen flex-col gap-1 px-1.5">
          <div className="flex h-7 shrink-0 items-center justify-end">
            <IconButton size="small" aria-label="Close menu" onClick={close}>
              <Close fontSize="small" />
            </IconButton>
          </div>
          <NavigationLinks collapsed={false} onNavigate={close} />
        </div>
      </Drawer>
    </>
  );
}
