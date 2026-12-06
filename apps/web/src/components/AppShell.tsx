import AppBar from "@mui/material/AppBar";
import Container from "@mui/material/Container";
import Toolbar from "@mui/material/Toolbar";
import Typography from "@mui/material/Typography";
import { Outlet } from "@tanstack/react-router";
import type { JSX } from "react";

import { ColorSchemeToggle } from "@/components/ColorSchemeToggle";

export function AppShell(): JSX.Element {
  return (
    <div className="flex min-h-svh flex-col">
      <AppBar
        color="inherit"
        elevation={0}
        position="static"
        className="border-b border-divider"
      >
        <Toolbar>
          <Typography component="span" variant="h6" className="flex-1">
            Agentic Software Factory
          </Typography>
          <ColorSchemeToggle />
        </Toolbar>
      </AppBar>
      <Container
        component="main"
        maxWidth="lg"
        className="flex flex-1 flex-col py-8"
      >
        <Outlet />
      </Container>
    </div>
  );
}
