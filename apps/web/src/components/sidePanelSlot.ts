import { createContext, use } from "react";

// The portal shell owns a full-height column on the right; a page renders its side panel into it
// so the panel can sit level with the top bar while its state stays with the page.
export const SidePanelSlotContext = createContext<HTMLElement | null>(null);

export function useSidePanelSlot(): HTMLElement | null {
  return use(SidePanelSlotContext);
}
