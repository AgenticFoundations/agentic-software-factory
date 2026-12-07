import { Outlet } from "@tanstack/react-router";
import type { JSX } from "react";

import { TopBar } from "@/components/TopBar";

export function RootLayout(): JSX.Element {
  return (
    <div className="flex h-svh flex-col bg-background">
      <TopBar />
      <div className="flex min-h-0 flex-1 flex-col">
        <Outlet />
      </div>
    </div>
  );
}
