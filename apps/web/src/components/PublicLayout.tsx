import { Outlet } from "@tanstack/react-router";
import type { JSX } from "react";

export function PublicLayout(): JSX.Element {
  return (
    <div className="flex min-h-0 flex-1 flex-col overflow-y-auto">
      <Outlet />
    </div>
  );
}
