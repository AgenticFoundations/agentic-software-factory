import Architecture from "@mui/icons-material/Architecture";
import AppBar from "@mui/material/AppBar";
import Avatar from "@mui/material/Avatar";
import Container from "@mui/material/Container";
import MuiLink from "@mui/material/Link";
import Toolbar from "@mui/material/Toolbar";
import Typography from "@mui/material/Typography";
import { Link, Outlet, useMatch, useRouterState } from "@tanstack/react-router";
import { lazy, Suspense, type JSX } from "react";

import { AccountControl } from "@/components/AccountControl";
import { ColorSchemeToggle } from "@/components/ColorSchemeToggle";

const ProjectCrumb = lazy(async () => {
  const module = await import("@/components/ProjectCrumb");
  return { default: module.ProjectCrumb };
});

export function AppShell(): JSX.Element {
  const isPortal = useRouterState({
    select: (state) => state.location.pathname.split("/", 2)[1] === "projects",
  });
  const workspace = useMatch({
    from: "/projects/$projectId",
    shouldThrow: false,
  });

  return (
    <div className="flex h-svh flex-col">
      <AppBar
        color="inherit"
        elevation={0}
        position="static"
        className="shrink-0 border-b border-divider"
      >
        <Container
          maxWidth={isPortal ? false : "lg"}
          className={isPortal ? "px-2" : undefined}
        >
          <Toolbar disableGutters className="gap-1 sm:gap-2">
            <MuiLink
              component={Link}
              to="/"
              aria-label="Agentic Software Factory home"
              underline="none"
              color="inherit"
              className="flex shrink-0 items-center gap-1.5"
            >
              <Avatar variant="rounded">
                <Architecture />
              </Avatar>
              <Typography component="span" variant="subtitle1">
                <span className="hidden sm:inline">
                  Agentic Software Factory
                </span>
                <abbr title="Agentic Software Factory" className="sm:hidden">
                  ASF
                </abbr>
              </Typography>
            </MuiLink>
            {isPortal && (
              <nav
                aria-label="Breadcrumb"
                className="flex min-w-0 items-center gap-1 border-l border-divider pl-1 sm:pl-2"
              >
                <MuiLink
                  component={Link}
                  to="/projects"
                  activeOptions={{ exact: true }}
                  variant="subtitle2"
                  underline="hover"
                >
                  Projects
                </MuiLink>
                {workspace && (
                  <Suspense fallback={null}>
                    <ProjectCrumb projectId={workspace.params.projectId} />
                  </Suspense>
                )}
              </nav>
            )}
            <div className="flex-1" />
            <ColorSchemeToggle />
            <AccountControl portal={isPortal} />
          </Toolbar>
        </Container>
      </AppBar>
      <div className="flex min-h-0 flex-1 flex-col overflow-y-auto">
        <Outlet />
      </div>
    </div>
  );
}
