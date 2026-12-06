import { getContrastRatio } from "@mui/material/styles";
import tailwindDefaults from "tailwindcss/defaultTheme";
import { describe, expect, it } from "vitest";

import { theme } from "@/theme";

// WCAG 2.2 AA minimum for normal-size text.
const MIN_TEXT_CONTRAST = 4.5;
const INTENTS = [
  "primary",
  "secondary",
  "success",
  "warning",
  "error",
  "info",
] as const;

const pairs = (["light", "dark"] as const).flatMap((scheme) => {
  const palette = theme.colorSchemes[scheme]?.palette;
  if (!palette) {
    throw new Error(`The theme has no ${scheme} color scheme.`);
  }
  const { background, text } = palette;
  const surfaces = { default: background.default, paper: background.paper };

  return [
    ...Object.entries(surfaces).flatMap(([surface, color]) => [
      {
        name: `${scheme} text.primary on ${surface}`,
        foreground: text.primary,
        background: color,
      },
      {
        name: `${scheme} text.secondary on ${surface}`,
        foreground: text.secondary,
        background: color,
      },
      ...INTENTS.map((intent) => ({
        name: `${scheme} ${intent} on ${surface}`,
        foreground: palette[intent].main,
        background: color,
      })),
    ]),
    ...INTENTS.map((intent) => ({
      name: `${scheme} ${intent} contrast text`,
      foreground: palette[intent].contrastText,
      background: palette[intent].main,
    })),
  ];
});

describe("theme", () => {
  it.each(pairs)(
    "$name meets WCAG AA text contrast",
    ({ foreground, background }) => {
      expect(getContrastRatio(foreground, background)).toBeGreaterThanOrEqual(
        MIN_TEXT_CONTRAST,
      );
    },
  );
});

const REM_PX = 16;

describe("theme breakpoints", () => {
  it.each(["sm", "md", "lg", "xl"] as const)(
    "%s matches Tailwind's breakpoint",
    (key) => {
      const rem = Number(tailwindDefaults.screens[key].replace(/rem$/, ""));

      expect(theme.breakpoints.values[key]).toBe(rem * REM_PX);
    },
  );
});
