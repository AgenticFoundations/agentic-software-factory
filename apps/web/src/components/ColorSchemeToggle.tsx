import DarkModeOutlined from "@mui/icons-material/DarkModeOutlined";
import LightModeOutlined from "@mui/icons-material/LightModeOutlined";
import IconButton from "@mui/material/IconButton";
import { useColorScheme } from "@mui/material/styles";
import type { JSX } from "react";

export function ColorSchemeToggle(): JSX.Element {
  const { mode, systemMode, setMode } = useColorScheme();
  const isDark = (mode === "system" ? systemMode : mode) === "dark";
  const next = isDark ? "light" : "dark";

  return (
    <IconButton
      aria-label={`Switch to ${next} mode`}
      color="inherit"
      onClick={() => {
        setMode(next);
      }}
    >
      {isDark ? <LightModeOutlined /> : <DarkModeOutlined />}
    </IconButton>
  );
}
