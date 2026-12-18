import { act } from "@testing-library/react";
import { vi } from "vitest";

export function stubViewport(
  isInitiallyWide = true,
): (isNextWide: boolean) => void {
  let isWide = isInitiallyWide;
  const listeners = new Set<() => void>();
  vi.stubGlobal("matchMedia", (media: string) => ({
    get matches() {
      return isWide;
    },
    media,
    addEventListener: (...[, listener]: [string, () => void]) => {
      listeners.add(listener);
    },
    removeEventListener: (...[, listener]: [string, () => void]) => {
      listeners.delete(listener);
    },
  }));
  return (isNextWide) => {
    isWide = isNextWide;
    act(() => {
      for (const listener of listeners) listener();
    });
  };
}
