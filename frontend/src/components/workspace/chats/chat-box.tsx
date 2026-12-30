import dynamic from "next/dynamic";
import { usePathname } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  type Layout,
  type PanelSize,
  usePanelRef,
} from "react-resizable-panels";

import {
  ResizableHandle,
  ResizablePanel,
  ResizablePanelGroup,
} from "@/components/ui/resizable";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
} from "@/components/ui/sheet";
import {
  areStringArraysEqual,
  collectThreadArtifactPaths,
} from "@/core/artifacts/utils";
import type { TaskSummary } from "@/core/coordination";
import { useI18n } from "@/core/i18n/hooks";
import type { WorkbenchTab } from "@/core/workbench/tabs";
import { env } from "@/env";
import { useIsMobile } from "@/hooks/use-mobile";
import { cn } from "@/lib/utils";

import { useArtifacts } from "../artifacts/context";
import { useMaybeBrowserView } from "../browser-view/context";
import { useWorkerPanel, WorkerPanelProvider } from "../coordination/context";
import { SessionRelationsCard } from "../coordination/session-relations-card";
import {
  MessageDetailsProvider,
  useMaybeMessageDetails,
} from "../message-details/context";
import { useThread } from "../messages/context";
import { useMaybeSidecar } from "../sidecar/context";
import { useWorkbench, WorkbenchProvider } from "../workbench/context";
import {
  WorkbenchStartPage,
  WorkbenchTabBar,
} from "../workbench/workbench-tab-bar";

function RightPanelLoading() {
  return (
    <div className="grid size-full place-items-center">
      <p role="status" className="text-muted-foreground text-sm">
        Loading panel…
      </p>
    </div>
  );
}

const ArtifactFileDetail = dynamic(
  () =>
    import("../artifacts/artifact-file-detail").then(
      (module) => module.ArtifactFileDetail,
    ),
  { loading: RightPanelLoading },
);
const BrowserViewPanel = dynamic(
  () =>
    import("../browser-view/browser-view-panel").then(
      (module) => module.BrowserViewPanel,
    ),
  { loading: RightPanelLoading },
);
const SidecarPanel = dynamic(
  () =>
    import("../sidecar/sidecar-panel").then((module) => module.SidecarPanel),
  { loading: RightPanelLoading },
);

const MessageDetailsPanel = dynamic(
  () =>
    import("../message-details/message-details-panel").then(
      (module) => module.MessageDetailsPanel,
    ),
  { loading: RightPanelLoading },
);

const WorkerThreadPanel = dynamic(
  () =>
    import("../coordination/worker-thread-panel").then(
      (module) => module.WorkerThreadPanel,
    ),
  { loading: RightPanelLoading },
);

const ChangesTab = dynamic(
  () => import("../workbench/changes-tab").then((module) => module.ChangesTab),
  { loading: RightPanelLoading },
);
const FilesTab = dynamic(
  () => import("../workbench/files-tab").then((module) => module.FilesTab),
  { loading: RightPanelLoading },
);
const LogTab = dynamic(
  () => import("../workbench/log-tab").then((module) => module.LogTab),
  { loading: RightPanelLoading },
);
const RunTab = dynamic(
  () => import("../workbench/run-tab").then((module) => module.RunTab),
  { loading: RightPanelLoading },
);

const NO_WORKERS: readonly TaskSummary[] = [];
const RIGHT_PANEL_ANIMATION_MS = 280;
const RIGHT_PANEL_DEFAULT_SIZE = "40%";

interface ChatBoxProps {
  children: React.ReactNode;
  threadId: string;
  browserEnabled?: boolean;
  workerTasks?: readonly TaskSummary[];
  allowWorkerReferences?: boolean;
}

function ChatBox(props: ChatBoxProps) {
  const { setOpen: setArtifactsOpen } = useArtifacts();
  const sidecar = useMaybeSidecar();
  const browserView = useMaybeBrowserView();
  const closeOtherPanels = useCallback(() => {
    setArtifactsOpen(false);
    sidecar?.close();
    browserView?.close();
  }, [setArtifactsOpen, sidecar, browserView]);

  return (
    <MessageDetailsProvider key={props.threadId} onSelect={closeOtherPanels}>
      <ChatBoxWithWorkers {...props} closeOtherPanels={closeOtherPanels} />
    </MessageDetailsProvider>
  );
}

function ChatBoxWithWorkers({
  closeOtherPanels,
  ...props
}: ChatBoxProps & { closeOtherPanels: () => void }) {
  const messageDetails = useMaybeMessageDetails();
  const isMobile = useIsMobile();
  const openWorker = useCallback(() => {
    closeOtherPanels();
    messageDetails?.close({ restoreFocus: false });
  }, [closeOtherPanels, messageDetails]);
  return (
    <WorkerPanelProvider
      tasks={props.workerTasks ?? NO_WORKERS}
      allowWorkerReferences={props.allowWorkerReferences}
      onOpen={openWorker}
      closeOnReference={isMobile}
    >
      <WorkbenchProvider
        threadId={props.threadId}
        browserEnabled={props.browserEnabled ?? true}
      >
        <ChatBoxContent {...props} isMobile={isMobile} />
      </WorkbenchProvider>
    </WorkerPanelProvider>
  );
}

const ChatBoxContent: React.FC<
  ChatBoxProps & {
    isMobile: boolean;
  }
> = ({ children, threadId, isMobile }) => {
  const { t } = useI18n();
  const { referenceClosing, onCloseAutoFocus } = useWorkerPanel();
  const {
    open: rightPanelOpen,
    activeTab,
    maximized,
    hide: hideRightPanel,
  } = useWorkbench();
  const { thread } = useThread();
  const pathname = usePathname();
  const threadIdRef = useRef(threadId);

  const {
    artifacts,
    setArtifacts,
    select: selectArtifact,
    deselect,
    selectedArtifact,
  } = useArtifacts();
  const [autoSelectFirstArtifact, setAutoSelectFirstArtifact] = useState(true);
  // A reopened thread can recover artifacts from its tool history.
  const stateArtifacts = thread.values.artifacts;
  const threadArtifactPaths = useMemo(
    () =>
      collectThreadArtifactPaths(
        Array.isArray(stateArtifacts) ? stateArtifacts : [],
        thread.messages,
      ),
    [stateArtifacts, thread.messages],
  );
  useEffect(() => {
    const threadArtifacts =
      threadArtifactPaths.length > 0 ? [...threadArtifactPaths] : undefined;

    if (threadIdRef.current !== threadId) {
      threadIdRef.current = threadId;
      deselect();
    }

    // Update artifacts from the current thread
    // An empty initial state must not erase artifacts restored by the provider
    // before the persisted thread state has arrived.
    if (threadArtifacts && !areStringArraysEqual(artifacts, threadArtifacts)) {
      setArtifacts(threadArtifacts);
    }

    // DO NOT automatically deselect the artifact when switching threads, because the artifacts auto discovering is not work now.
    // if (
    //   selectedArtifact &&
    //   !thread.values.artifacts?.includes(selectedArtifact)
    // ) {
    //   deselect();
    // }

    if (
      env.NEXT_PUBLIC_STATIC_WEBSITE_ONLY === "true" &&
      autoSelectFirstArtifact
    ) {
      if (threadArtifacts && threadArtifacts.length > 0) {
        setAutoSelectFirstArtifact(false);
        selectArtifact(threadArtifacts[0]!);
      }
    }
  }, [
    threadId,
    artifacts,
    autoSelectFirstArtifact,
    deselect,
    selectArtifact,
    selectedArtifact,
    setArtifacts,
    threadArtifactPaths,
  ]);

  // Null on the start page. Kept while the panel closes, so its content does
  // not vanish before the panel does.
  const [closingTab, setClosingTab] = useState<WorkbenchTab | null>(activeTab);
  const renderedTab = rightPanelOpen ? activeTab : closingTab;
  const [contentMounted, setContentMounted] = useState(rightPanelOpen);

  const resizableIdBase = useMemo(() => {
    return pathname.replace(/[^a-zA-Z0-9_-]+/g, "-").replace(/^-+|-+$/g, "");
  }, [pathname]);

  const sidePanelRef = usePanelRef();
  // Width the panel reopens at: the last size the user dragged it to.
  const openSizeRef = useRef(RIGHT_PANEL_DEFAULT_SIZE);
  // While the panel width animates, the content is held at its final width and
  // clipped instead of reflowing every frame — a reflowing message list keeps
  // re-running its scroll-to-bottom (pinned by the sidecar scroll regression
  // test), and re-wrapping text mid-animation looks unsettled. Expressed in
  // `cqw` against the group so it tracks the final width even if the group
  // itself resizes during the animation.
  const [pinnedContentWidth, setPinnedContentWidth] = useState<string | null>(
    null,
  );
  // Size transitions belong to open/close only: leaving them on during a drag
  // would interpolate every pointer frame and make the handle feel laggy.
  const [animatingRightPanel, setAnimatingRightPanel] = useState(false);
  const rightPanelOpenRef = useRef(rightPanelOpen);
  // Read once: `defaultSize` only applies on mount, the effect below owns every
  // later open/close.
  const [initialRightPanelSize] = useState(() =>
    rightPanelOpen ? RIGHT_PANEL_DEFAULT_SIZE : "0%",
  );

  const handleSidePanelResize = useCallback((size: PanelSize) => {
    if (!rightPanelOpenRef.current || size.asPercentage <= 0) {
      return;
    }
    openSizeRef.current = `${size.asPercentage}%`;
  }, []);

  const handlePanelGroupLayoutChanged = useCallback(
    (layout: Layout) => {
      if (
        !rightPanelOpenRef.current ||
        layout[`${resizableIdBase}-side`] !== 0
      ) {
        return;
      }

      // Finalize a drag-collapse only after the pointer is released. Closing
      // from onResize at the first 0% frame would break a continuous gesture
      // that reaches the edge and then reverses before release.
      hideRightPanel();
    },
    [hideRightPanel, resizableIdBase],
  );

  useEffect(() => {
    if (rightPanelOpenRef.current === rightPanelOpen) {
      return;
    }
    rightPanelOpenRef.current = rightPanelOpen;

    setAnimatingRightPanel(true);
    if (!rightPanelOpen) {
      // Remember the width now: the closing animation reports shrinking sizes,
      // so sampling those would reopen the panel a few pixels wide.
      const size = sidePanelRef.current?.getSize().asPercentage ?? 0;
      if (size > 0) {
        openSizeRef.current = `${size}%`;
      }
    }

    const openPercentage = Number.parseFloat(openSizeRef.current);
    setPinnedContentWidth(
      Number.isFinite(openPercentage) ? `${openPercentage}cqw` : null,
    );

    // resize() rather than expand(): the library expands to `minSize` until it
    // has recorded a size of its own, which would reopen narrower than before.
    if (rightPanelOpen) {
      sidePanelRef.current?.resize(openSizeRef.current);
    } else {
      sidePanelRef.current?.collapse();
    }

    const timeout = window.setTimeout(() => {
      setAnimatingRightPanel(false);
      setPinnedContentWidth(null);
    }, RIGHT_PANEL_ANIMATION_MS);

    return () => {
      window.clearTimeout(timeout);
    };
  }, [rightPanelOpen, sidePanelRef]);

  useEffect(() => {
    if (rightPanelOpen) {
      setClosingTab(activeTab);
      setContentMounted(true);
      return;
    }

    const timeout = window.setTimeout(() => {
      setContentMounted(false);
    }, RIGHT_PANEL_ANIMATION_MS);

    return () => {
      window.clearTimeout(timeout);
    };
  }, [activeTab, rightPanelOpen]);

  const rightPanelContent = (rightPanelOpen || contentMounted) && (
    <div className="flex size-full min-h-0 flex-col">
      <WorkbenchTabBar canMaximize={!isMobile} />
      <div
        role={renderedTab ? "tabpanel" : undefined}
        className={cn("min-h-0 flex-1", renderedTab?.kind === "file" && "p-3")}
      >
        <RightPanelContent tab={renderedTab} threadId={threadId} />
      </div>
    </div>
  );

  if (isMobile) {
    return (
      <>
        <div className="relative size-full min-w-0">{children}</div>
        <Sheet
          open={rightPanelOpen}
          onOpenChange={(open) => {
            if (!open) hideRightPanel();
          }}
        >
          <SheetContent
            className={cn(
              "w-[calc(100vw-1rem)] max-w-none gap-0 p-0 sm:max-w-md [&>button]:hidden",
              referenceClosing &&
                renderedTab?.kind === "worker" &&
                "data-[state=closed]:animate-none",
            )}
            side="right"
            onCloseAutoFocus={onCloseAutoFocus}
          >
            <SheetHeader className="sr-only">
              <SheetTitle>
                {renderedTab?.kind === "worker"
                  ? t.coordinationTasks.relations
                  : t.workbench.title}
              </SheetTitle>
              <SheetDescription>{t.workbench.description}</SheetDescription>
            </SheetHeader>
            <div className="min-h-0 flex-1">{rightPanelContent}</div>
          </SheetContent>
        </Sheet>
      </>
    );
  }

  return (
    <ResizablePanelGroup
      id={`${resizableIdBase}-group`}
      orientation="horizontal"
      onLayoutChanged={handlePanelGroupLayoutChanged}
      className={cn(
        "[container-type:inline-size] relative size-full min-h-0",
        // The sized flex item is the library's own `[data-panel]` element, not
        // the child `className` lands on, so the open/close transition has to be
        // addressed from here.
        animatingRightPanel &&
          "[&>[data-panel]]:transition-[flex-grow] [&>[data-panel]]:duration-[280ms] [&>[data-panel]]:ease-out motion-reduce:[&>[data-panel]]:transition-none",
      )}
    >
      <ResizablePanel
        id={`${resizableIdBase}-chat`}
        minSize="30%"
        className="relative min-h-0 min-w-0"
      >
        <div
          className="@container relative size-full min-h-0 min-w-0"
          id="chat"
          inert={maximized && rightPanelOpen}
        >
          {children}
          {!rightPanelOpen && <SessionRelationsCard />}
        </div>
      </ResizablePanel>
      <ResizableHandle
        id={`${resizableIdBase}-separator`}
        withHandle
        disabled={!rightPanelOpen}
        className={cn(
          "opacity-33 transition-opacity duration-200 ease-out hover:opacity-100 motion-reduce:transition-none",
          !rightPanelOpen && "pointer-events-none opacity-0",
        )}
      />
      <ResizablePanel
        id={`${resizableIdBase}-side`}
        panelRef={sidePanelRef}
        collapsible
        collapsedSize="0%"
        defaultSize={initialRightPanelSize}
        minSize="20%"
        onResize={handleSidePanelResize}
        className="min-h-0 min-w-0"
      >
        <aside
          aria-hidden={!rightPanelOpen}
          className={cn(
            "size-full min-h-0 min-w-0 overflow-hidden transition-opacity duration-[280ms] ease-out motion-reduce:transition-none",
            rightPanelOpen ? "opacity-100" : "pointer-events-none opacity-0",
            // Over the chat instead of beside it: the panel keeps its width
            // for the way back.
            maximized &&
              rightPanelOpen &&
              "bg-background absolute inset-0 z-40",
          )}
          id="artifacts"
        >
          <div
            className="ml-auto h-full"
            style={
              pinnedContentWidth === null
                ? undefined
                : { width: pinnedContentWidth }
            }
          >
            {rightPanelContent}
          </div>
        </aside>
      </ResizablePanel>
    </ResizablePanelGroup>
  );
};

function RightPanelContent({
  tab,
  threadId,
}: {
  tab: WorkbenchTab | null;
  threadId: string;
}) {
  switch (tab?.kind) {
    case undefined:
      return <WorkbenchStartPage />;
    case "worker":
      return <WorkerThreadPanel />;
    case "details":
      return <MessageDetailsPanel />;
    case "browser":
      return <BrowserViewPanel threadId={threadId} className="size-full" />;
    case "sidecar":
      return <SidecarPanel />;
    case "changes":
      return <ChangesTab />;
    case "files":
      return <FilesTab />;
    case "log":
      return <LogTab />;
    case "run":
      return <RunTab />;
    case "file":
      return (
        <ArtifactFileDetail
          className="size-full"
          filepath={tab.artifact!}
          threadId={threadId}
        />
      );
  }
}

export { ChatBox };
