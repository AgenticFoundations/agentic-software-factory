import Paper from "@mui/material/Paper";
import useMediaQuery from "@mui/material/useMediaQuery";
import { Outlet } from "@tanstack/react-router";
import { useState, type JSX } from "react";

import { DesktopSidebar, MobileSidebar } from "@/components/GlobalNavigation";
import { SidePanelSlotContext } from "@/components/sidePanelSlot";
import { TopBar } from "@/components/TopBar";
import { theme } from "@/theme";

export function PortalShell(): JSX.Element {
  const isDesktop = useMediaQuery(theme.breakpoints.up("md"));
  const [sidePanel, setSidePanel] = useState<HTMLDivElement | null>(null);
  return (
    <SidePanelSlotContext value={sidePanel}>
      <div className="flex h-svh flex-col bg-background">
        <TopBar start={!isDesktop && <MobileSidebar />} />
        <div className="flex min-h-0 flex-1 gap-1 md:pr-2 md:pb-2">
          {isDesktop && <DesktopSidebar />}
          <Paper
            variant={isDesktop ? "outlined" : "elevation"}
            elevation={0}
            square={!isDesktop}
            className="flex min-w-0 flex-1 flex-col overflow-hidden"
          >
            <div className="flex min-h-0 flex-1 flex-col">
              <Outlet />
            </div>
          </Paper>
          <div ref={setSidePanel} className="flex shrink-0 empty:hidden" />
        </div>
      </div>
    </SidePanelSlotContext>
  );
}
