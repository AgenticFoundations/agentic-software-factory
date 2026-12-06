import { createTheme } from "@mui/material/styles";

declare module "@mui/material/styles" {
  interface CssThemeVariables {
    enabled: true;
  }
}

const zinc = {
  50: "#FAFAFA",
  100: "#F4F4F5",
  200: "#E4E4E7",
  300: "#D4D4D8",
  400: "#A1A1AA",
  500: "#71717A",
  600: "#52525B",
  700: "#3F3F46",
  800: "#27272A",
  900: "#18181B",
  950: "#09090B",
} as const;

const onLight = "#FFFFFF";
const onDark = zinc[950];

export const theme = createTheme({
  cssVariables: { colorSchemeSelector: "class" },
  colorSchemes: {
    light: {
      palette: {
        grey: zinc,
        background: { default: zinc[50], paper: onLight },
        text: { primary: zinc[900], secondary: zinc[600] },
        divider: zinc[200],
        primary: { main: "#0F766E", contrastText: onLight },
        secondary: { main: "#9C27B0", contrastText: onLight },
        success: { main: "#15803D", contrastText: onLight },
        warning: { main: "#B45309", contrastText: onLight },
        error: { main: "#B91C1C", contrastText: onLight },
        info: { main: "#0369A1", contrastText: onLight },
      },
    },
    dark: {
      palette: {
        grey: zinc,
        background: { default: zinc[950], paper: zinc[900] },
        text: { primary: zinc[50], secondary: zinc[400] },
        divider: zinc[800],
        primary: { main: "#2DD4BF", contrastText: onDark },
        secondary: { main: "#CE93D8", contrastText: onDark },
        success: { main: "#4ADE80", contrastText: onDark },
        warning: { main: "#FBBF24", contrastText: onDark },
        error: { main: "#F87171", contrastText: onDark },
        info: { main: "#38BDF8", contrastText: onDark },
      },
    },
  },
  typography: {
    fontFamily: 'system-ui, -apple-system, "Segoe UI", Roboto, sans-serif',
  },
  shape: { borderRadius: 8 },
});
