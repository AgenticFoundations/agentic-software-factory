import Check from "@mui/icons-material/Check";
import UnfoldMore from "@mui/icons-material/UnfoldMore";
import Button from "@mui/material/Button";
import Divider from "@mui/material/Divider";
import ListItemIcon from "@mui/material/ListItemIcon";
import ListItemText from "@mui/material/ListItemText";
import Menu from "@mui/material/Menu";
import MenuItem from "@mui/material/MenuItem";
import { createLink } from "@tanstack/react-router";
import { useId, useState, type JSX } from "react";

import { useGetProject, useListProjects } from "@/api/generated/controlPlane";

const MenuLink = createLink(MenuItem);
// The switcher is for jumping between recent projects; the full list lives on the Projects page.
const SWITCHER_LIMIT = 10;

function ProjectMenu({
  projectId,
  anchor,
  menuId,
  onClose,
}: {
  readonly projectId: string;
  readonly anchor: HTMLElement;
  readonly menuId: string;
  readonly onClose: () => void;
}): JSX.Element {
  const { data } = useListProjects({ limit: SWITCHER_LIMIT });
  return (
    <Menu
      id={menuId}
      open
      anchorEl={anchor}
      onClose={onClose}
      slotProps={{ list: { "aria-label": "Switch project", dense: true } }}
    >
      {data?.items.map((project) => (
        <MenuLink
          key={project.id}
          to="/projects/$projectId"
          params={{ projectId: project.id }}
          selected={project.id === projectId}
          onClick={onClose}
          className="min-w-30"
        >
          <ListItemText
            slotProps={{ primary: { noWrap: true } }}
            className="max-w-40"
          >
            {project.name}
          </ListItemText>
          {project.id === projectId && (
            <ListItemIcon className="justify-end">
              <Check fontSize="small" />
            </ListItemIcon>
          )}
        </MenuLink>
      ))}
      <Divider />
      <MenuLink to="/projects" onClick={onClose}>
        All projects
      </MenuLink>
    </Menu>
  );
}

export function ProjectSwitcher({
  projectId,
}: {
  readonly projectId: string;
}): JSX.Element {
  const { data } = useGetProject(projectId, { query: { enabled: false } });
  const [anchor, setAnchor] = useState<HTMLElement | null>(null);
  const menuId = useId();
  return (
    <>
      <Button
        color="inherit"
        size="small"
        endIcon={<UnfoldMore fontSize="small" />}
        aria-haspopup="menu"
        aria-expanded={anchor !== null}
        aria-controls={anchor ? menuId : undefined}
        onClick={(event) => {
          setAnchor(event.currentTarget);
        }}
        // Cancels the button's padding so the name sits as close to the separator as the link before it.
        className="-ml-1.5 min-w-0"
      >
        <span className="truncate">{data?.name ?? "Project"}</span>
      </Button>
      {anchor && (
        <ProjectMenu
          projectId={projectId}
          anchor={anchor}
          menuId={menuId}
          onClose={() => {
            setAnchor(null);
          }}
        />
      )}
    </>
  );
}
