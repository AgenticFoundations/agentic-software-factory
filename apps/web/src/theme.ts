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
    // App scale (14px body): h4 page titles, h6 section titles; the larger variants are for the public pages.
    h4: {
      fontSize: "1.5rem",
      fontWeight: 650,
      letterSpacing: "-0.025em",
      lineHeight: 1.25,
    },
    h5: { fontWeight: 640, letterSpacing: "-0.035em" },
    h6: {
      fontSize: "1rem",
      fontWeight: 620,
      letterSpacing: "-0.015em",
      lineHeight: 1.4,
    },
    subtitle1: {
      fontSize: "0.9375rem",
      fontWeight: 620,
      letterSpacing: "-0.015em",
      lineHeight: 1.45,
    },
    subtitle2: { fontSize: "0.8125rem", fontWeight: 600, lineHeight: 1.45 },
    body1: { fontSize: "0.875rem", lineHeight: 1.55 },
    body2: { fontSize: "0.8125rem", lineHeight: 1.5 },
    caption: { fontSize: "0.75rem", lineHeight: 1.45 },
    button: {
      fontSize: "0.875rem",
      textTransform: "none",
      fontWeight: 500,
      letterSpacing: "-0.01em",
    },
    // Small uppercase labels that name a group, such as sidebar sections.
    overline: {
      fontWeight: 600,
      fontSize: "0.6875rem",
      letterSpacing: "0.06em",
      lineHeight: 1.5,
    },
    fontFamily: 'system-ui, -apple-system, "Segoe UI", Roboto, sans-serif',
  },
  shape: { borderRadius: 12 },
  components: {
    MuiButton: {
      defaultProps: { disableElevation: true },
      styleOverrides: {
        // One control height across the app: 40px buttons match 40px fields; small buttons are 32px.
        root: ({ theme }) => ({
          borderRadius: 8,
          paddingInline: 16,
          minHeight: 40,
          variants: [
            {
              props: { size: "small" },
              style: { paddingInline: 12, minHeight: 32 },
            },
            // A disabled primary action stays recognisable as that action, just not ready yet.
            {
              props: { variant: "contained", color: "primary" },
              style: {
                "&.Mui-disabled": {
                  backgroundColor: theme.vars.palette.primary.main,
                  color: theme.vars.palette.primary.contrastText,
                  opacity: 0.4,
                },
              },
            },
          ],
        }),
      },
    },
    MuiListItemButton: {
      styleOverrides: {
        root: ({ theme }) => ({
          borderRadius: 8,
          "&.Mui-selected": {
            color: theme.vars.palette.primary.main,
            "& .MuiSvgIcon-root": { color: theme.vars.palette.primary.main },
          },
        }),
      },
    },
    MuiAvatar: {
      styleOverrides: {
        // Square avatars are the ASF brand mark: an inverted tile that reads in both color schemes.
        square: ({ theme }) => ({
          borderRadius: 10,
          backgroundColor: theme.vars.palette.text.primary,
          color: theme.vars.palette.background.paper,
        }),
        // Circular avatars stand for agents, the only place the secondary (orchid) color appears.
        circular: ({ theme }) => ({
          backgroundColor: `rgba(${theme.vars.palette.secondary.mainChannel} / 0.12)`,
          color: theme.vars.palette.secondary.main,
        }),
        rounded: ({ theme }) => ({
          borderRadius: 10,
          fontSize: "0.88rem",
          fontWeight: 650,
          backgroundColor: `rgba(${theme.vars.palette.primary.mainChannel} / 0.10)`,
          color: theme.vars.palette.primary.main,
        }),
      },
    },
    // Tab labels sit on the page's left edge instead of inside padded boxes.
    MuiTabs: { styleOverrides: { root: { minHeight: 44 } } },
    MuiTab: {
      styleOverrides: {
        root: ({ theme }) => ({
          minWidth: 0,
          minHeight: 44,
          paddingInline: 0,
          marginRight: theme.spacing(3),
        }),
      },
    },
    // 40px fields: the density of a working tool, not a marketing form.
    MuiTextField: { defaultProps: { size: "small" } },
    MuiTableCell: {
      styleOverrides: {
        root: ({ theme }) => ({
          padding: theme.spacing(2, 3),
          [theme.breakpoints.down("sm")]: { padding: theme.spacing(1.5) },
        }),
        head: ({ theme }) => ({
          ...theme.typography.body2,
          fontWeight: 600,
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
