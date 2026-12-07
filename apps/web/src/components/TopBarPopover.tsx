import Popover from "@mui/material/Popover";
import type { JSX, ReactNode } from "react";

export function TopBarPopover({
  id,
  label,
  anchor,
  onClose,
  children,
}: {
  readonly id: string;
  readonly label: string;
  readonly anchor: HTMLElement | null;
  readonly onClose: () => void;
  readonly children: ReactNode;
}): JSX.Element {
  return (
    <Popover
      open={anchor !== null}
      anchorEl={anchor}
      onClose={onClose}
      anchorOrigin={{ vertical: "bottom", horizontal: "right" }}
      transformOrigin={{ vertical: "top", horizontal: "right" }}
      slotProps={{
        paper: {
          id,
          role: "dialog",
          "aria-label": label,
          className: "flex w-34 max-w-screen flex-col gap-0.5 p-2",
        },
      }}
    >
      {children}
    </Popover>
  );
}
