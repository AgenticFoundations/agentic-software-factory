import Button from "@mui/material/Button";
import Popover from "@mui/material/Popover";
import Typography from "@mui/material/Typography";
import { useId, useState, type JSX } from "react";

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
      <Popover
        open={anchor !== null}
        anchorEl={anchor}
        onClose={() => {
          setAnchor(null);
        }}
        anchorOrigin={{ vertical: "bottom", horizontal: "right" }}
        transformOrigin={{ vertical: "top", horizontal: "right" }}
        slotProps={{
          paper: {
            id,
            role: "dialog",
            "aria-label": "Account",
            className: "flex w-34 max-w-screen flex-col gap-0.5 p-2",
          },
        }}
      >
        <Typography variant="subtitle2">Not signed in</Typography>
        <Typography variant="body2" color="textSecondary">
          Login is not implemented yet.
        </Typography>
      </Popover>
    </>
  );
}
