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

import { useListProjects } from "@/api/generated/controlPlane";
import { useCurrentProject } from "@/components/useCurrentProject";

const MenuLink = createLink(MenuItem);
// The switcher jumps between the newest projects; the full list lives on the Projects page.
const SWITCHER_LIMIT = 10;

function ProjectMenuItems({
  projectId,
  onClose,
}: {
  readonly projectId: string;
  readonly onClose: () => void;
}): JSX.Element {
  const query = useListProjects({ limit: SWITCHER_LIMIT });
  if (query.isPending) return <MenuItem disabled>Loading projects…</MenuItem>;
  if (query.isError)
    return (
      <MenuItem onClick={() => void query.refetch()}>
        Couldn&apos;t load projects. Retry
      </MenuItem>
    );
  return (
    <>
      {query.data.items.map((project) => (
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
    </>
  );
}

export function ProjectSwitcher(): JSX.Element {
  const project = useCurrentProject();
  const [anchor, setAnchor] = useState<HTMLElement | null>(null);
  const menuId = useId();
  const close = (): void => {
    setAnchor(null);
  };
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
        <span className="truncate">{project.name}</span>
      </Button>
      {anchor && (
        <Menu
          id={menuId}
          open
          anchorEl={anchor}
          onClose={close}
          slotProps={{ list: { "aria-label": "Switch project", dense: true } }}
        >
          <ProjectMenuItems projectId={project.id} onClose={close} />
          <Divider />
          <MenuLink to="/projects" onClick={close}>
            All projects
          </MenuLink>
        </Menu>
      )}
    </>
  );
}
