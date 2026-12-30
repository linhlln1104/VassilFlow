"use client";

import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useState,
  type ReactNode,
} from "react";

export interface BrowserViewFrame {
  screenshot: string;
  url?: string;
  title?: string;
  action?: string;
}

interface BrowserViewContextValue {
  open: boolean;
  /** A new frame opened it, not the user. */
  openedByAgent: boolean;
  latestFrame: BrowserViewFrame | null;
  pushFrame: (frame: BrowserViewFrame) => void;
  openPanel: () => void;
  close: () => void;
}

const BrowserViewContext = createContext<BrowserViewContextValue | null>(null);

export function BrowserViewProvider({ children }: { children: ReactNode }) {
  const [openedBy, setOpenedBy] = useState<"user" | "agent" | null>(null);
  const [latestFrame, setLatestFrame] = useState<BrowserViewFrame | null>(null);

  const pushFrame = useCallback((frame: BrowserViewFrame) => {
    setLatestFrame((prev) => {
      const sameFrame =
        prev?.screenshot === frame.screenshot &&
        prev?.url === frame.url &&
        prev?.title === frame.title &&
        prev?.action === frame.action;
      if (sameFrame) {
        return prev;
      }
      if (prev?.screenshot !== frame.screenshot) {
        // A new browser frame arrived — surface the panel automatically.
        setOpenedBy((current) => current ?? "agent");
      }
      return frame;
    });
  }, []);

  const openPanel = useCallback(() => setOpenedBy("user"), []);
  const close = useCallback(() => setOpenedBy(null), []);

  const value = useMemo(
    () => ({
      open: openedBy !== null,
      openedByAgent: openedBy === "agent",
      latestFrame,
      pushFrame,
      openPanel,
      close,
    }),
    [openedBy, latestFrame, pushFrame, openPanel, close],
  );

  return (
    <BrowserViewContext.Provider value={value}>
      {children}
    </BrowserViewContext.Provider>
  );
}

export function useMaybeBrowserView(): BrowserViewContextValue | null {
  return useContext(BrowserViewContext);
}

export function useBrowserView(): BrowserViewContextValue {
  const ctx = useContext(BrowserViewContext);
  if (!ctx) {
    throw new Error("useBrowserView must be used within a BrowserViewProvider");
  }
  return ctx;
}
