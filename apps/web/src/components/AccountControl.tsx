import Button from "@mui/material/Button";
import Typography from "@mui/material/Typography";
import { useId, useState, type JSX } from "react";

import { TopBarPopover } from "@/components/TopBarPopover";

export function AccountControl(): JSX.Element {
  const [anchor, setAnchor] = useState<HTMLElement | null>(null);
  const id = useId();
  return (
    <>
      <Button
        variant="contained"
        aria-haspopup="dialog"
        aria-expanded={anchor !== null}
        aria-controls={anchor ? id : undefined}
        onClick={(event) => {
          setAnchor(event.currentTarget);
        }}
      >
        Log in
      </Button>
      <TopBarPopover
        id={id}
        label="Account"
        anchor={anchor}
        onClose={() => {
          setAnchor(null);
        }}
      >
        <Typography variant="subtitle2">Not signed in</Typography>
        <Typography variant="body2" color="textSecondary">
          Login is not implemented yet.
        </Typography>
      </TopBarPopover>
    </>
  );
}
