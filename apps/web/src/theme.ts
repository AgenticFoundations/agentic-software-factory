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

const white = "#FFFFFF";

export const theme = createTheme({
  cssVariables: { colorSchemeSelector: "class" },
  colorSchemes: {
    light: {
      palette: {
        grey: zinc,
        background: { default: zinc[50], paper: white },
        text: { primary: zinc[900], secondary: zinc[600] },
        divider: zinc[200],
        primary: { main: "#0F766E", contrastText: white },
        secondary: { main: "#9C27B0", contrastText: white },
        success: { main: "#15803D", contrastText: white },
        warning: { main: "#B45309", contrastText: white },
        error: { main: "#B91C1C", contrastText: white },
        info: { main: "#0369A1", contrastText: white },
      },
    },
    dark: {
      palette: {
        grey: zinc,
        background: { default: zinc[950], paper: zinc[900] },
        text: { primary: zinc[50], secondary: zinc[400] },
        divider: zinc[800],
        primary: { main: "#2DD4BF", contrastText: zinc[950] },
        secondary: { main: "#CE93D8", contrastText: zinc[950] },
        success: { main: "#4ADE80", contrastText: zinc[950] },
        warning: { main: "#FBBF24", contrastText: zinc[950] },
        error: { main: "#F87171", contrastText: zinc[950] },
        info: { main: "#38BDF8", contrastText: zinc[950] },
      },
    },
  },
  // Tailwind's default breakpoints, so MUI props and Tailwind variants switch layouts at the same widths.
  breakpoints: { values: { xs: 0, sm: 640, md: 768, lg: 1024, xl: 1280 } },
  typography: {
    fontFamily: 'system-ui, -apple-system, "Segoe UI", Roboto, sans-serif',
  },
  shape: { borderRadius: 8 },
});
