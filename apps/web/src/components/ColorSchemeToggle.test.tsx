import { ThemeProvider } from "@mui/material/styles";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { ColorSchemeToggle } from "@/components/ColorSchemeToggle";
import { theme } from "@/theme";

describe("ColorSchemeToggle", () => {
  it("switches between light and dark mode", async () => {
    const user = userEvent.setup();
    render(
      <ThemeProvider theme={theme} defaultMode="light">
        <ColorSchemeToggle />
      </ThemeProvider>,
    );

    await user.click(
      screen.getByRole("button", { name: "Switch to dark mode" }),
    );
    expect(document.documentElement).toHaveClass("dark");

    await user.click(
      screen.getByRole("button", { name: "Switch to light mode" }),
    );
    expect(document.documentElement).toHaveClass("light");
  });
});
