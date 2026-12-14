import Architecture from "@mui/icons-material/Architecture";
import AppBar from "@mui/material/AppBar";
import Avatar from "@mui/material/Avatar";
import MuiLink from "@mui/material/Link";
import Toolbar from "@mui/material/Toolbar";
import Typography from "@mui/material/Typography";
import useMediaQuery from "@mui/material/useMediaQuery";
import { Link, useMatch } from "@tanstack/react-router";
import type { JSX } from "react";

import { AccountControl } from "@/components/AccountControl";
import { ColorSchemeToggle } from "@/components/ColorSchemeToggle";
import { MobileSidebar } from "@/components/Sidebar";
import { theme } from "@/theme";

export function TopBar(): JSX.Element {
  const inProjects = useMatch({ from: "/projects", shouldThrow: false });
  const inAgents = useMatch({ from: "/agents", shouldThrow: false });
  const hasAppChrome = inProjects !== undefined || inAgents !== undefined;
  const isDesktop = useMediaQuery(theme.breakpoints.up("md"));
  return (
    <AppBar color="transparent" elevation={0} position="static">
      <Toolbar disableGutters className="h-7 min-h-7 gap-1 px-2">
        {hasAppChrome && !isDesktop && <MobileSidebar />}
        <MuiLink
          component={Link}
          to="/"
          aria-label="Agentic Software Factory home"
          underline="none"
          color="inherit"
          className="flex min-w-0 shrink-0 items-center gap-1.5"
        >
          <Avatar variant="square">
            <Architecture />
          </Avatar>
          <Typography component="span" variant="subtitle1">
            <span className="hidden sm:inline">Agentic Software Factory</span>
            <span className="sm:hidden">ASF</span>
          </Typography>
        </MuiLink>
        <div className="flex-1" />
        <ColorSchemeToggle />
        <AccountControl />
      </Toolbar>
    </AppBar>
  );
}
