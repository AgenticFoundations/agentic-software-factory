import Close from "@mui/icons-material/Close";
import FolderOutlined from "@mui/icons-material/FolderOutlined";
import KeyboardDoubleArrowLeft from "@mui/icons-material/KeyboardDoubleArrowLeft";
import KeyboardDoubleArrowRight from "@mui/icons-material/KeyboardDoubleArrowRight";
import Menu from "@mui/icons-material/Menu";
import Drawer from "@mui/material/Drawer";
import IconButton from "@mui/material/IconButton";
import ListItemButton from "@mui/material/ListItemButton";
import Tooltip from "@mui/material/Tooltip";
import Typography from "@mui/material/Typography";
import { createLink } from "@tanstack/react-router";
import { useEffect, useId, useState, type JSX } from "react";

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
    ],
  },
] as const;

const COLLAPSED_KEY = "asf.sidebar.collapsed";
const TOGGLE_KEY = "[";

function isStoredCollapsed(): boolean {
  try {
    return localStorage.getItem(COLLAPSED_KEY) === "true";
  } catch {
    return false;
  }
}

function storeCollapsed(isCollapsed: boolean): void {
  try {
    localStorage.setItem(COLLAPSED_KEY, String(isCollapsed));
  } catch {
    // Storage can be unavailable (private mode, blocked site data); the choice then lasts for the session.
  }
}

function isTyping(target: EventTarget | null): boolean {
  return (
    target instanceof HTMLElement &&
    (target.isContentEditable ||
      ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName))
  );
}

function NavigationLinks({
  compact,
  onNavigate,
}: {
  readonly compact: boolean;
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
          {!compact && (
            <Typography
              variant="overline"
              color="textSecondary"
              className="mt-px mb-1 flex h-3 items-center px-1"
            >
              {title}
            </Typography>
          )}
          {items.map(({ label, to, icon }) => (
            <Tooltip key={to} title={compact ? label : ""} placement="right">
              <NavLink
                to={to}
                aria-label={label}
                activeProps={{ selected: true }}
                onClick={onNavigate}
                className={`gap-1.5 py-1 ${compact ? "justify-center px-0" : "px-2"}`}
              >
                {icon}
                {!compact && label}
              </NavLink>
            </Tooltip>
          ))}
        </div>
      ))}
    </nav>
  );
}

export function DesktopSidebar(): JSX.Element {
  const [compact, setCompact] = useState(isStoredCollapsed);
  const toggle = (): void => {
    setCompact((current) => {
      storeCollapsed(!current);
      return !current;
    });
  };
  useEffect(() => {
    function onKeyDown(event: KeyboardEvent): void {
      if (
        event.key !== TOGGLE_KEY ||
        event.metaKey ||
        event.ctrlKey ||
        event.altKey ||
        isTyping(event.target)
      )
        return;
      event.preventDefault();
      toggle();
    }
    addEventListener("keydown", onKeyDown);
    return () => {
      removeEventListener("keydown", onKeyDown);
    };
  }, []);
  const label = compact ? "Expand sidebar" : "Collapse sidebar";
  return (
    <aside
      aria-label="Sidebar"
      className={`flex shrink-0 flex-col gap-1 pt-3 pr-1 pb-2 pl-2 ${compact ? "w-8" : "w-34"}`}
    >
      <div className="flex-1 overflow-y-auto">
        <NavigationLinks compact={compact} />
      </div>
      <div className={`flex ${compact ? "justify-center" : "justify-end"}`}>
        <Tooltip title={`${label} (${TOGGLE_KEY})`} placement="right">
          <IconButton
            size="small"
            aria-label={label}
            aria-expanded={!compact}
            aria-keyshortcuts={TOGGLE_KEY}
            onClick={toggle}
          >
            {compact ? (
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
          <NavigationLinks compact={false} onNavigate={close} />
        </div>
      </Drawer>
    </>
  );
}
