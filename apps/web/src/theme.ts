import { createTheme, type SxProps, type Theme } from "@mui/material/styles";

declare module "@mui/material/styles" {
  interface CssThemeVariables {
    enabled: true;
  }
}

const monospace = "ui-monospace, SFMono-Regular, Menlo, monospace";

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

const coverInk = "#05100F";
const white = "#FFFFFF";

export const theme = createTheme({
  cssVariables: { colorSchemeSelector: "class" },
  colorSchemes: {
    light: {
      palette: {
        grey: zinc,
        background: { default: "#F5F6F4", paper: white },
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
    h2: {
      fontSize: "clamp(2.5rem, 5vw, 3.75rem)",
      fontWeight: 640,
      letterSpacing: "-0.055em",
      lineHeight: 1.02,
    },
    h3: {
      fontSize: "clamp(2rem, 4vw, 2.75rem)",
      fontWeight: 630,
      letterSpacing: "-0.045em",
    },
    h5: { fontWeight: 640, letterSpacing: "-0.035em" },
    subtitle1: { fontWeight: 640, letterSpacing: "-0.022em" },
    subtitle2: { fontWeight: 600 },
    button: {
      textTransform: "none",
      fontWeight: 650,
      letterSpacing: "-0.015em",
    },
    overline: {
      fontFamily: monospace,
      fontWeight: 600,
      fontSize: "0.69rem",
      letterSpacing: "0.075em",
      lineHeight: 1.75,
    },
    fontFamily: 'system-ui, -apple-system, "Segoe UI", Roboto, sans-serif',
  },
  shape: { borderRadius: 12 },
  components: {
    MuiButton: {
      defaultProps: { disableElevation: true },
      styleOverrides: {
        root: { borderRadius: 8, paddingInline: 16, minHeight: 40 },
      },
    },
    MuiAvatar: {
      styleOverrides: {
        rounded: ({ theme }) => ({
          borderRadius: 10,
          fontSize: "0.88rem",
          fontWeight: 650,
          backgroundColor: `rgba(${theme.vars.palette.primary.mainChannel} / 0.10)`,
          color: theme.vars.palette.primary.main,
        }),
      },
    },
    MuiAppBar: {
      styleOverrides: {
        root: ({ theme }) => ({
          backgroundColor: theme.vars.palette.background.paper,
          "& .MuiAvatar-root": {
            backgroundColor: theme.vars.palette.text.primary,
            color: theme.vars.palette.background.paper,
          },
        }),
      },
    },
    MuiTableCell: {
      styleOverrides: {
        root: ({ theme }) => ({
          padding: theme.spacing(2, 3),
          [theme.breakpoints.down("sm")]: { padding: theme.spacing(1.5) },
        }),
        head: ({ theme }) => ({
          ...theme.typography.overline,
          color: theme.vars.palette.text.secondary,
          backgroundColor: theme.vars.palette.background.default,
        }),
      },
    },
    MuiTableRow: {
      styleOverrides: {
        root: {
          "&:last-child > td, &:last-child > th[scope=row]": {
            borderBottom: 0,
          },
        },
      },
    },
    MuiCssBaseline: {
      styleOverrides: (theme) => ({
        code: { fontFamily: monospace, fontSize: "0.92em" },
        "a:focus-visible, .MuiButtonBase-root.Mui-focusVisible": {
          outline: `2px solid ${theme.vars.palette.primary.main}`,
          outlineOffset: 2,
        },
      }),
    },
  },
});

export const coverStyles: SxProps<Theme> = (theme) => ({
  backgroundColor: coverInk,
  backgroundImage: "none",
  color: white,
  "&::before": {
    content: '""',
    position: "absolute",
    inset: 0,
    zIndex: -1,
    pointerEvents: "none",
    background: `linear-gradient(90deg, ${coverInk} 8%, transparent 60%)`,
  },
  [theme.breakpoints.down("sm")]: {
    "&::before": {
      background: `linear-gradient(90deg, ${coverInk} 5%, rgb(5 16 15 / 85%) 48%, rgb(5 16 15 / 12%))`,
    },
  },
  "& .MuiTypography-body1": { color: zinc[300] },
});
