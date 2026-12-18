import useMediaQuery from "@mui/material/useMediaQuery";

import { theme } from "@/theme";

export function useIsDesktop(): boolean {
  return useMediaQuery(theme.breakpoints.up("md"));
}
