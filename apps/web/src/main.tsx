import "@/styles.css";

import CssBaseline from "@mui/material/CssBaseline";
import { ThemeProvider } from "@mui/material/styles";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { RouterProvider } from "@tanstack/react-router";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { router } from "@/router";
import { theme } from "@/theme";

const container = document.querySelector("#root");
if (!container) {
  throw new Error("index.html must contain a #root element.");
}

const queryClient = new QueryClient();

createRoot(container).render(
  <StrictMode>
    <ThemeProvider noSsr theme={theme}>
      <CssBaseline />
      <QueryClientProvider client={queryClient}>
        <RouterProvider router={router} />
      </QueryClientProvider>
    </ThemeProvider>
  </StrictMode>,
);
