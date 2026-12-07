import DarkModeOutlined from "@mui/icons-material/DarkModeOutlined";
import LightModeOutlined from "@mui/icons-material/LightModeOutlined";
import IconButton from "@mui/material/IconButton";
import { useColorScheme } from "@mui/material/styles";
import type { JSX } from "react";

export function ColorSchemeToggle(): JSX.Element {
  const { mode, systemMode, setMode } = useColorScheme();
  const isDark = (mode === "system" ? systemMode : mode) === "dark";
  const nextMode = isDark ? "light" : "dark";

  const label = `Switch to ${nextMode} mode`;
  return (
    <IconButton
      title={label}
      aria-label={label}
      color="inherit"
      onClick={() => {
        setMode(nextMode);
      }}
    >
      {isDark ? <LightModeOutlined /> : <DarkModeOutlined />}
    </IconButton>
  );
}
