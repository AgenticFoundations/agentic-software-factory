import AccountCircleOutlined from "@mui/icons-material/AccountCircleOutlined";
import Button from "@mui/material/Button";
import IconButton from "@mui/material/IconButton";
import Typography from "@mui/material/Typography";
import {
  lazy,
  Suspense,
  useId,
  useState,
  type JSX,
  type MouseEvent,
} from "react";

const Popover = lazy(() => import("@mui/material/Popover"));

export function AccountControl({
  portal,
}: {
  readonly portal: boolean;
}): JSX.Element {
  const [anchor, setAnchor] = useState<HTMLButtonElement | null>(null);
  const id = useId();
  const trigger = {
    "aria-haspopup": "dialog" as const,
    "aria-expanded": anchor !== null,
    "aria-controls": anchor ? id : undefined,
    onClick: (event: MouseEvent<HTMLButtonElement>) => {
      setAnchor(event.currentTarget);
    },
  };
  return (
    <>
      {portal ? (
        <IconButton title="Account" aria-label="Account" {...trigger}>
          <AccountCircleOutlined />
        </IconButton>
      ) : (
        <Button variant="contained" {...trigger}>
          Log in
        </Button>
      )}
      {anchor && (
        <Suspense fallback={null}>
          <Popover
            open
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
                className: "p-2",
              },
            }}
          >
            <Typography variant="subtitle2">Account</Typography>
            <Typography variant="body2" color="textSecondary">
              Login is not implemented yet.
            </Typography>
          </Popover>
        </Suspense>
      )}
    </>
  );
}
