import useMediaQuery from "@mui/material/useMediaQuery";
import { Outlet } from "@tanstack/react-router";
import type { JSX } from "react";

import { Sidebar } from "@/components/Sidebar";
import { theme } from "@/theme";

export function AppLayout(): JSX.Element {
  const isDesktop = useMediaQuery(theme.breakpoints.up("md"));
  return (
    <div className="flex min-h-0 flex-1 gap-1 md:pr-2 md:pb-2">
      {isDesktop && <Sidebar />}
      <Outlet />
    </div>
  );
}
