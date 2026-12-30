"use client";

import {
  AppWindowIcon,
  BotIcon,
  FileDiffIcon,
  FolderTreeIcon,
  ListTreeIcon,
  type LucideIcon,
  Maximize2Icon,
  MessageSquareTextIcon,
  Minimize2Icon,
  MonitorIcon,
  PanelRightIcon,
  PlayIcon,
  PlusIcon,
  ScrollTextIcon,
  XIcon,
} from "lucide-react";
import { useEffect, useRef } from "react";

import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { resolveArtifactOpenURL } from "@/core/artifacts/viewer";
import { workerDisplayTitle } from "@/core/coordination";
import { useI18n } from "@/core/i18n/hooks";
import { getFileName } from "@/core/utils/files";
import {
  filePathOfTab,
  type WorkbenchTab,
  type WorkbenchTabKind,
} from "@/core/workbench/tabs";
import { env } from "@/env";
import { cn } from "@/lib/utils";

import { useMaybeWorkerPanel } from "../coordination/context";
import { FileTypeIcon } from "../file-type-icon";
import { useMaybeMessageDetails } from "../message-details/context";
import { Tooltip } from "../tooltip";

import { useMaybeWorkbench, useWorkbench } from "./context";

const TAB_ICONS: Record<Exclude<WorkbenchTabKind, "file">, LucideIcon> = {
  changes: FileDiffIcon,
  files: FolderTreeIcon,
  log: ScrollTextIcon,
  run: PlayIcon,
  browser: MonitorIcon,
  sidecar: MessageSquareTextIcon,
  details: ListTreeIcon,
  worker: BotIcon,
};

export interface WorkbenchChoice {
  key: string;
  icon: LucideIcon;
  label: string;
  hint: string;
  open: () => void;
}

/** What the `+` menu and the start page offer. */
export function useWorkbenchChoices(): WorkbenchChoice[] {
  const { t } = useI18n();
  const workbench = useWorkbench();
  const choices: WorkbenchChoice[] =
    env.NEXT_PUBLIC_STATIC_WEBSITE_ONLY === "true"
      ? []
      : (["changes", "run", "files", "log"] as const).map((kind) => ({
          key: kind,
          icon: TAB_ICONS[kind],
          label: t.workbench.tabs[kind],
          hint: t.workbench.hints[kind],
          open: () => workbench.show(kind),
        }));
  if (workbench.showSidecar) {
    choices.push({
      key: "sidecar",
      icon: TAB_ICONS.sidecar,
      label: t.sidecar.title,
      hint: t.workbench.hints.sidecar,
      open: workbench.showSidecar,
    });
  }
  if (workbench.showBrowser) {
    choices.push({
      key: "browser",
      icon: TAB_ICONS.browser,
      label: t.workbench.tabs.browser,
      hint: t.workbench.hints.browser,
      open: workbench.showBrowser,
    });
  }
  return choices;
}

function useTabTitle() {
  const { t } = useI18n();
  const details = useMaybeMessageDetails();
  const worker = useMaybeWorkerPanel();
  return (tab: WorkbenchTab): string => {
    if (tab.kind === "file") return getFileName(filePathOfTab(tab));
    if (tab.kind === "sidecar") return t.sidecar.title;
    if (tab.kind === "details") {
      return details?.selectedDetail?.title ?? t.workbench.tabs.details;
    }
    if (tab.kind === "worker") {
      const item = worker?.tasks.find(
        ({ task }) => task.id === worker.selectedTaskId,
      );
      return item
        ? workerDisplayTitle(item, t.pages.untitled)
        : t.coordinationTasks.relations;
    }
    return t.workbench.tabs[tab.kind];
  };
}

/** Where a tab opens as a window of its own; null when it lives in this page only. */
function windowURL(tab: WorkbenchTab, threadId: string): string | null {
  if (tab.kind === "file") {
    return resolveArtifactOpenURL({ filepath: filePathOfTab(tab), threadId });
  }
  if (
    tab.kind === "browser" ||
    tab.kind === "sidecar" ||
    tab.kind === "details" ||
    tab.kind === "worker"
  ) {
    return null;
  }
  return `${window.location.pathname}?panel=${tab.kind}&expand=1`;
}

export function WorkbenchTabBar({ canMaximize }: { canMaximize: boolean }) {
  const { t } = useI18n();
  const workbench = useWorkbench();
  const choices = useWorkbenchChoices();
  const titleOf = useTabTitle();
  const { tabs, activeTab, maximized, setMaximized } = workbench;
  const activeRef = useRef<HTMLDivElement | null>(null);
  const activeId = activeTab?.id;

  useEffect(() => {
    activeRef.current?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }, [activeId]);

  const move = (event: React.KeyboardEvent, index: number) => {
    const step =
      event.key === "ArrowRight" ? 1 : event.key === "ArrowLeft" ? -1 : 0;
    if (step === 0) return;
    event.preventDefault();
    const buttons = event.currentTarget
      .closest('[role="tablist"]')
      ?.querySelectorAll<HTMLElement>('[role="tab"]');
    buttons?.[(index + step + tabs.length) % tabs.length]?.focus();
  };

  return (
    <div className="flex h-12 shrink-0 items-center gap-1 border-b px-2">
      <div
        role="tablist"
        aria-label={t.workbench.title}
        className="flex min-w-0 items-center gap-1 overflow-x-auto [scrollbar-width:none]"
      >
        {tabs.map((tab, index) => {
          const active = tab.id === activeId;
          const title = titleOf(tab);
          const Icon = tab.kind === "file" ? null : TAB_ICONS[tab.kind];
          return (
            <div
              key={tab.id}
              ref={active ? activeRef : undefined}
              role="presentation"
              className={cn(
                "group flex h-8 max-w-48 shrink-0 items-center rounded-md",
                active ? "bg-muted" : "hover:bg-muted/50",
              )}
              onAuxClick={(event) => {
                if (event.button === 1) workbench.closeTab(tab);
              }}
            >
              <button
                type="button"
                role="tab"
                aria-selected={active}
                tabIndex={active || (!activeId && index === 0) ? 0 : -1}
                title={tab.kind === "file" ? filePathOfTab(tab) : title}
                className={cn(
                  "focus-visible:ring-ring flex h-full min-w-0 items-center gap-1.5 rounded-md pl-2 text-xs outline-none focus-visible:ring-2",
                  active ? "text-foreground" : "text-muted-foreground",
                  tab.preview && "italic",
                )}
                onClick={() => workbench.activate(tab)}
                onKeyDown={(event) => {
                  if (event.key === "Delete") {
                    event.preventDefault();
                    workbench.closeTab(tab);
                    return;
                  }
                  move(event, index);
                }}
              >
                {Icon ? (
                  <Icon className="size-3.5 shrink-0" />
                ) : (
                  <FileTypeIcon filename={title} compact />
                )}
                <span className="truncate">{title}</span>
              </button>
              <Button
                size="icon-sm"
                variant="ghost"
                tabIndex={-1}
                className={cn(
                  "size-7 shrink-0 hover:bg-transparent",
                  !active &&
                    "opacity-0 group-focus-within:opacity-100 group-hover:opacity-100",
                )}
                aria-label={t.workbench.closeTab(title)}
                onClick={() => workbench.closeTab(tab)}
              >
                <XIcon className="size-3.5" />
              </Button>
            </div>
          );
        })}
      </div>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <Button
            size="icon-sm"
            variant="ghost"
            className="shrink-0"
            aria-label={t.workbench.addTab}
            title={t.workbench.addTab}
          >
            <PlusIcon />
          </Button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="start">
          {choices.map(({ key, icon: Icon, label, open }) => (
            <DropdownMenuItem key={key} onSelect={open}>
              <Icon />
              {label}
            </DropdownMenuItem>
          ))}
        </DropdownMenuContent>
      </DropdownMenu>
      <div className="flex-1" />
      {canMaximize && (
        <Tooltip
          content={maximized ? t.workbench.restore : t.workbench.maximize}
        >
          <Button
            size="icon-sm"
            variant="ghost"
            aria-label={maximized ? t.workbench.restore : t.workbench.maximize}
            aria-pressed={maximized}
            onClick={() => setMaximized(!maximized)}
          >
            {maximized ? <Minimize2Icon /> : <Maximize2Icon />}
          </Button>
        </Tooltip>
      )}
      {activeTab && <OpenInWindow tab={activeTab} />}
      <Tooltip content={t.workbench.close}>
        <Button
          size="icon-sm"
          variant="ghost"
          aria-label={t.workbench.close}
          data-testid="workbench-close"
          onClick={workbench.hide}
        >
          <XIcon />
        </Button>
      </Tooltip>
    </div>
  );
}

function OpenInWindow({ tab }: { tab: WorkbenchTab }) {
  const { t } = useI18n();
  const { threadId } = useWorkbench();
  if (typeof window === "undefined") return null;
  const url = windowURL(tab, threadId);
  if (!url) return null;
  return (
    <Tooltip content={t.workbench.openWindow}>
      <Button
        size="icon-sm"
        variant="ghost"
        aria-label={t.workbench.openWindow}
        onClick={() => window.open(url, "_blank", "noopener,noreferrer")}
      >
        <AppWindowIcon />
      </Button>
    </Tooltip>
  );
}

/** The chat header's button: hides the panel, or brings back its last tab. */
export function WorkbenchTrigger() {
  const { t } = useI18n();
  const workbench = useMaybeWorkbench();
  if (!workbench) return null;
  const label = workbench.open ? t.workbench.close : t.workbench.open;
  return (
    <Tooltip content={label}>
      <Button
        aria-label={label}
        aria-pressed={workbench.open}
        className="text-muted-foreground hover:text-foreground"
        data-testid="workbench-trigger"
        size="icon"
        type="button"
        variant={workbench.open ? "secondary" : "ghost"}
        onClick={workbench.toggle}
      >
        <PanelRightIcon />
      </Button>
    </Tooltip>
  );
}

export function WorkbenchStartPage() {
  const { t } = useI18n();
  const choices = useWorkbenchChoices();
  return (
    <div className="flex size-full items-center justify-center overflow-y-auto p-4">
      <div className="flex w-full max-w-sm flex-col gap-3">
        <h2 className="text-sm font-medium">{t.workbench.startTitle}</h2>
        <ul className="flex flex-col gap-1">
          {choices.map(({ key, icon: Icon, label, hint, open }) => (
            <li key={key}>
              <Button
                variant="ghost"
                className="h-auto w-full justify-start gap-3 px-3 py-2 text-left whitespace-normal"
                onClick={open}
              >
                <Icon className="text-muted-foreground" />
                <span className="flex min-w-0 flex-col">
                  <span>{label}</span>
                  <span className="text-muted-foreground text-xs font-normal">
                    {hint}
                  </span>
                </span>
              </Button>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}
