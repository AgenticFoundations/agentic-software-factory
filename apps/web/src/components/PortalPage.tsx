import type { JSX, ReactNode } from "react";

// Every portal page shares one left edge and width, so content doesn't shift between pages.
export function PortalPage({
  children,
}: {
  readonly children: ReactNode;
}): JSX.Element {
  return (
    <main className="min-h-0 min-w-0 flex-1 overflow-y-auto px-2 pt-2 pb-6 sm:px-4 sm:pt-3">
      <div className="flex flex-col gap-3">{children}</div>
    </main>
  );
}
