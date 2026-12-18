import "@/styles.css";

import CssBaseline from "@mui/material/CssBaseline";
import { StyledEngineProvider, ThemeProvider } from "@mui/material/styles";
import { QueryClientProvider } from "@tanstack/react-query";
import { RouterProvider } from "@tanstack/react-router";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { createAppQueryClient } from "@/api/queryClient";
import { createAppRouter } from "@/router";
import { theme } from "@/theme";

const container = document.querySelector("#root");
if (!container) {
  throw new Error("index.html must contain a #root element.");
}

const queryClient = createAppQueryClient();
const router = createAppRouter(queryClient);

createRoot(container).render(
  <StrictMode>
    <StyledEngineProvider enableCssLayer>
      <ThemeProvider noSsr theme={theme}>
        <CssBaseline />
        <QueryClientProvider client={queryClient}>
          <RouterProvider router={router} />
        </QueryClientProvider>
      </ThemeProvider>
    </StyledEngineProvider>
  </StrictMode>,
);
