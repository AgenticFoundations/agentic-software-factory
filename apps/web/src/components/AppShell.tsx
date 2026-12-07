import { Outlet, useRouterState } from "@tanstack/react-router";
import { lazy, Suspense, type JSX } from "react";

import { TopBar } from "@/components/TopBar";

// The portal is code-split so the public home page doesn't load it.
const PortalShell = lazy(async () => {
  const module = await import("@/components/PortalShell");
  return { default: module.PortalShell };
});

function PublicShell(): JSX.Element {
  return (
    <div className="flex h-svh flex-col bg-background">
      <TopBar />
      <div className="flex min-h-0 flex-1 flex-col overflow-y-auto">
        <Outlet />
      </div>
    </div>
  );
}

export function AppShell(): JSX.Element {
  const isPortal = useRouterState({
    select: (state) => state.location.pathname.split("/", 2)[1] === "projects",
  });
  if (!isPortal) return <PublicShell />;
  return (
    <Suspense fallback={null}>
      <PortalShell />
    </Suspense>
  );
}
