"use client";

import {
  createContext,
  type ReactNode,
  useContext,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from "react";

import { useAuth } from "@/core/auth/AuthProvider";
import { useI18n } from "@/core/i18n/hooks";
import {
  fileTab,
  filePathOfTab,
  isOwnTabKind,
  neighbourOf,
  type OwnTabKind,
  readStoredWorkbench,
  storeWorkbench,
  upsertTab,
  type WorkbenchTab,
} from "@/core/workbench/tabs";
import { env } from "@/env";

import { useArtifacts } from "../artifacts/context";
import { useMaybeBrowserView } from "../browser-view/context";
import { useWorkerPanel } from "../coordination/context";
import { useMaybeMessageDetails } from "../message-details/context";
import { useMaybeSidecar } from "../sidecar/context";

import { stopPreview } from "./preview-api";

/** `start` is the page with the choices, shown while there is no tab. */
type OwnView = OwnTabKind | "start";

interface WorkbenchContextValue {
  threadId: string;
  open: boolean;
  tabs: readonly WorkbenchTab[];
  /** The tab on screen; null while the panel is closed or on its start page. */
  activeTab: WorkbenchTab | null;
  maximized: boolean;
  setMaximized: (maximized: boolean) => void;
  /** Open one of the panel's own tabs. */
  show: (kind: OwnTabKind, options?: Partial<WorkbenchTab>) => void;
  /** Open a file as a tab of its own. */
  showFile: (path: string) => void;
  showBrowser: (() => void) | null;
  showSidecar: (() => void) | null;
  activate: (tab: WorkbenchTab) => void;
  closeTab: (tab: WorkbenchTab) => void;
  /** Hide the panel and keep its tabs. */
  hide: () => void;
  toggle: () => void;
}

const WorkbenchContext = createContext<WorkbenchContextValue | null>(null);

type Surface =
  | "worker"
  | "sidecar"
  | "browser"
  | "own"
  | "artifacts"
  | "details";

// Which one stays when several open in the same moment.
const SURFACES: readonly Surface[] = [
  "worker",
  "sidecar",
  "browser",
  "own",
  "artifacts",
  "details",
];

const isStaticSite = env.NEXT_PUBLIC_STATIC_WEBSITE_ONLY === "true";

function requestedPanel(): { panel: string; expand: boolean } | null {
  const query = new URLSearchParams(window.location.search);
  const panel = query.get("panel");
  return panel ? { panel, expand: query.get("expand") === "1" } : null;
}

/**
 * One panel with tabs over surfaces that each keep their own state.
 *
 * Files, side chat, the agent's browser, details and workers stay in their
 * providers, so every existing way to open them still works. This layer turns
 * the one that is open into the active tab, remembers the others as tabs and
 * lets the surface that was opened last win.
 */
export function WorkbenchProvider({
  threadId,
  browserEnabled,
  children,
}: {
  threadId: string;
  browserEnabled: boolean;
  children: ReactNode;
}) {
  const { t } = useI18n();
  const { user } = useAuth();
  const owner = user?.id ?? "local";
  const artifacts = useArtifacts();
  const sidecar = useMaybeSidecar();
  const browserView = useMaybeBrowserView();
  const messageDetails = useMaybeMessageDetails();
  const worker = useWorkerPanel();

  const [tabs, setTabs] = useState<WorkbenchTab[]>([]);
  const [own, setOwn] = useState<OwnView | null>(null);
  const [maximized, setMaximized] = useState(false);
  const [restored, setRestored] = useState(false);
  const lastActiveRef = useRef<string | null>(null);

  const artifactsOpen =
    artifacts.open && (!isStaticSite || artifacts.artifacts.length > 0);
  const flags: Record<Surface, boolean> = {
    worker: worker.open,
    sidecar: sidecar?.open ?? false,
    browser: browserEnabled && (browserView?.open ?? false),
    own: own !== null,
    artifacts: artifactsOpen,
    details: messageDetails?.open ?? false,
  };
  const surface = SURFACES.find((name) => flags[name]) ?? null;

  const shown = useMemo<WorkbenchTab | null>(() => {
    if (surface === "own") {
      return own === null || own === "start" ? null : { id: own, kind: own };
    }
    if (surface === "artifacts") {
      return artifacts.selectedArtifact
        ? fileTab(artifacts.selectedArtifact, artifacts.autoSelect)
        : { id: "files", kind: "files" };
    }
    return surface ? { id: surface, kind: surface } : null;
  }, [artifacts.autoSelect, artifacts.selectedArtifact, own, surface]);

  // The tab of a surface that opened by itself is in the row from its first frame.
  const allTabs = useMemo(
    () => (shown ? upsertTab(tabs, shown) : tabs),
    [shown, tabs],
  );
  const activeTab = shown
    ? (allTabs.find((tab) => tab.id === shown.id) ?? null)
    : null;

  const closeSurface = (name: Surface) => {
    if (name === "worker") worker.close();
    if (name === "sidecar") sidecar?.close();
    if (name === "browser") browserView?.close();
    if (name === "own") setOwn(null);
    if (name === "artifacts") artifacts.setOpen(false);
    if (name === "details") messageDetails?.close({ restoreFocus: false });
  };

  useEffect(() => {
    if (!shown) return;
    lastActiveRef.current = shown.id;
    setTabs((current) => upsertTab(current, shown));
  }, [shown]);

  useEffect(() => {
    if (surface === null) setMaximized(false);
  }, [surface]);

  useEffect(() => {
    if (!browserEnabled && browserView?.open) browserView.close();
  }, [browserEnabled, browserView]);

  // Restore once per thread: the chat box remounts this provider for another one.
  useEffect(() => {
    const stored = readStoredWorkbench(owner, threadId);
    if (stored) {
      setTabs((current) =>
        current.reduce((all, tab) => upsertTab(all, tab), stored.tabs),
      );
      lastActiveRef.current = stored.active;
    }
    const requested = requestedPanel();
    const kind = requested?.panel ?? (stored?.open ? stored.active : null);
    // On a phone the panel covers the chat, so it only opens when asked to.
    if (kind && isOwnTabKind(kind) && (requested || window.innerWidth >= 768)) {
      setOwn(kind);
      setMaximized(requested?.expand ?? false);
    }
    setRestored(true);
  }, [owner, threadId]);

  useEffect(() => {
    if (!restored) return;
    storeWorkbench(owner, threadId, {
      tabs: allTabs,
      active: shown?.id ?? lastActiveRef.current,
      open: surface !== null,
    });
  }, [allTabs, owner, restored, shown, surface, threadId]);

  const closeAll = () => {
    for (const name of SURFACES) if (flags[name]) closeSurface(name);
  };
  const hide = () => {
    // Back to where the details were opened from.
    if (flags.details) messageDetails?.close();
    for (const name of SURFACES) {
      if (flags[name] && name !== "details") closeSurface(name);
    }
  };

  const canActivate = (tab: WorkbenchTab) => {
    if (tab.kind === "browser") return browserEnabled && browserView !== null;
    if (tab.kind === "sidecar") return sidecar !== null;
    if (tab.kind === "details") return Boolean(messageDetails?.selectedDetail);
    if (tab.kind === "worker") return worker.selectedTaskId !== null;
    return true;
  };

  const activate = (tab: WorkbenchTab) => {
    if (tab.id === shown?.id) return;
    if (tab.kind === "file") {
      artifacts.select(tab.artifact!);
      artifacts.setOpen(true);
    } else if (tab.kind === "browser") {
      browserView?.openPanel();
    } else if (tab.kind === "sidecar") {
      sidecar?.openSidecar();
    } else if (tab.kind === "details") {
      if (messageDetails?.selectedDetail) {
        messageDetails.select(messageDetails.selectedDetail);
      }
    } else if (tab.kind === "worker") {
      if (worker.selectedTaskId) worker.openTask(worker.selectedTaskId);
    } else {
      setOwn(tab.kind);
    }
  };

  const show = (kind: OwnTabKind, options?: Partial<WorkbenchTab>) => {
    setTabs((current) => upsertTab(current, { ...options, id: kind, kind }));
    setOwn(kind);
  };

  const closeTab = (tab: WorkbenchTab) => {
    if (tab.kind === "file") {
      const path = filePathOfTab(tab);
      const draft = artifacts.drafts[path];
      if (draft && draft.draftContent !== draft.baselineContent) {
        if (!window.confirm(t.artifactEditing.discardChanges)) return;
        artifacts.setDrafts(({ [path]: _discarded, ...others }) => others);
      }
      artifacts.setEditingPath((current) =>
        current === path ? null : current,
      );
    }
    if (tab.kind === "sidecar" && sidecar && !sidecar.sidecarThreadId) {
      // Nothing was sent yet: closing discards what was picked for it.
      sidecar.clearArtifactEdit();
      sidecar.clearActiveReferences();
    }
    if (tab.kind === "run") void stopPreview(threadId);
    const reachable = allTabs.filter(
      (item) => item.id === tab.id || canActivate(item),
    );
    const next = neighbourOf(reachable, tab.id);
    setTabs(allTabs.filter((item) => item.id !== tab.id));
    if (tab.id !== shown?.id) return;
    if (!next) {
      hide();
      return;
    }
    closeAll();
    activate(next);
  };

  const toggle = () => {
    if (surface !== null) {
      hide();
      return;
    }
    const reachable = allTabs.filter(canActivate);
    const last =
      reachable.find((tab) => tab.id === lastActiveRef.current) ??
      reachable.at(-1);
    if (last) activate(last);
    else setOwn("start");
  };

  const previousFlagsRef = useRef<Partial<Record<Surface, boolean>>>({});
  const settle = () => {
    const previous = previousFlagsRef.current;
    previousFlagsRef.current = flags;
    const openNow = SURFACES.filter((name) => flags[name]);
    if (openNow.length < 2) return;
    // What the agent opens by itself gets a tab but does not take the panel
    // from what the user reads.
    const byAgent = (name: Surface) =>
      (name === "artifacts" && artifacts.autoSelect) ||
      (name === "browser" && Boolean(browserView?.openedByAgent));
    const opened = openNow.filter((name) => !previous[name]);
    const winner =
      opened.find((name) => !byAgent(name)) ??
      openNow.find((name) => !opened.includes(name)) ??
      openNow[0];
    for (const name of openNow) {
      if (name === winner) continue;
      const selected = artifacts.selectedArtifact;
      if (byAgent(name) && opened.includes(name)) {
        const tab: WorkbenchTab | null =
          name === "browser"
            ? { id: "browser", kind: "browser" }
            : selected
              ? fileTab(selected, true)
              : null;
        if (tab) setTabs((current) => upsertTab(current, tab));
      }
      closeSurface(name);
    }
  };

  const latest = {
    settle,
    show,
    activate,
    closeTab,
    hide,
    toggle,
    showFile: (path: string) => activate(fileTab(path)),
  };
  // The surfaces hand out new functions with every render; the panel's own
  // stay the same, so a message list that uses them does not render again.
  const latestRef = useRef(latest);
  useLayoutEffect(() => {
    latestRef.current = latest;
  });
  const openSurfaces = SURFACES.filter((name) => flags[name]).join(" ");
  // Before the browser paints, so that two open surfaces never flicker.
  useLayoutEffect(() => {
    latestRef.current.settle();
  }, [openSurfaces]);
  const actions = useMemo(
    () => ({
      show: (...args: Parameters<typeof show>) =>
        latestRef.current.show(...args),
      showFile: (path: string) => latestRef.current.showFile(path),
      activate: (tab: WorkbenchTab) => latestRef.current.activate(tab),
      closeTab: (tab: WorkbenchTab) => latestRef.current.closeTab(tab),
      hide: () => latestRef.current.hide(),
      toggle: () => latestRef.current.toggle(),
    }),
    [],
  );

  const openBrowser = browserView?.openPanel;
  const openSidecar = sidecar?.openSidecar;
  const open = surface !== null;
  const value = useMemo<WorkbenchContextValue>(
    () => ({
      threadId,
      open,
      tabs: allTabs,
      activeTab,
      maximized,
      setMaximized,
      showBrowser: browserEnabled && openBrowser ? openBrowser : null,
      showSidecar: openSidecar ?? null,
      ...actions,
    }),
    [
      actions,
      activeTab,
      allTabs,
      browserEnabled,
      maximized,
      open,
      openBrowser,
      openSidecar,
      threadId,
    ],
  );
  return (
    <WorkbenchContext.Provider value={value}>
      {children}
    </WorkbenchContext.Provider>
  );
}

export function useMaybeWorkbench() {
  return useContext(WorkbenchContext);
}

export function useWorkbench() {
  const workbench = useMaybeWorkbench();
  if (!workbench) throw new Error("WorkbenchProvider is required");
  return workbench;
}
