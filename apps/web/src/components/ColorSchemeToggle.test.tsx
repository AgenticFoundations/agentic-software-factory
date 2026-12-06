import { ThemeProvider } from "@mui/material/styles";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { ColorSchemeToggle } from "@/components/ColorSchemeToggle";
import { theme } from "@/theme";

function renderToggle(): ReturnType<typeof render> {
  return render(
    <ThemeProvider noSsr defaultMode="light" theme={theme}>
      <ColorSchemeToggle />
    </ThemeProvider>,
  );
}

describe("ColorSchemeToggle", () => {
  it("switches between light and dark mode", async () => {
    const user = userEvent.setup();
    renderToggle();

    await user.click(
      screen.getByRole("button", { name: "Switch to dark mode" }),
    );
    expect(document.documentElement).toHaveClass("dark");
    expect(document.documentElement).not.toHaveClass("light");

    await user.click(
      screen.getByRole("button", { name: "Switch to light mode" }),
    );
    expect(document.documentElement).toHaveClass("light");
    expect(document.documentElement).not.toHaveClass("dark");
  });

  it("keeps the chosen mode after the app reloads", async () => {
    const user = userEvent.setup();
    const { unmount } = renderToggle();
    await user.click(
      screen.getByRole("button", { name: "Switch to dark mode" }),
    );
    unmount();

    renderToggle();

    expect(
      screen.getByRole("button", { name: "Switch to light mode" }),
    ).toBeInTheDocument();
  });
});
