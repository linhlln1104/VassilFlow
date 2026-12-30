import { parseWriteFileArtifact } from "@/core/artifacts/preview";

export const WORKBENCH_TAB_KINDS = [
  "file",
  "changes",
  "files",
  "log",
  "run",
  "browser",
  "sidecar",
  "details",
  "worker",
] as const;

export type WorkbenchTabKind = (typeof WORKBENCH_TAB_KINDS)[number];

/** The tabs whose content the side panel owns; the others live in their own provider. */
export type OwnTabKind = "changes" | "files" | "log" | "run";

export interface WorkbenchTab {
  id: string;
  kind: WorkbenchTabKind;
  /** `file`: what the viewer opens, a path or a `write-file:` address. */
  artifact?: string;
  /** `file`: opened by the agent's work, so its next file takes this tab over. */
  preview?: boolean;
  /** `changes`: one run, or null for the newest one that changed something. */
  runId?: string | null;
  /** `run`: the folder or page to start, or null when the server finds it. */
  path?: string | null;
}

export interface StoredWorkbench {
  tabs: WorkbenchTab[];
  active: string | null;
  open: boolean;
}

const STORAGE_PREFIX = "vassilflow:workbench:v1";
const MAX_THREADS = 50;
const MAX_TABS = 20;
const OWN_KINDS: ReadonlySet<string> = new Set([
  "changes",
  "files",
  "log",
  "run",
]);

export function isOwnTabKind(kind: string): kind is OwnTabKind {
  return OWN_KINDS.has(kind);
}

/** Every write to a file has its own address; they all share the file's tab. */
export function fileTab(artifact: string, preview = false): WorkbenchTab {
  const path = parseWriteFileArtifact(artifact)?.path ?? artifact;
  return { id: `file:${path}`, kind: "file", artifact, preview };
}

export function filePathOfTab(tab: WorkbenchTab): string {
  return tab.id.slice("file:".length);
}

/** Add a tab, or bring the one with the same id up to date. */
export function upsertTab(
  tabs: readonly WorkbenchTab[],
  tab: WorkbenchTab,
): WorkbenchTab[] {
  const index = tabs.findIndex((item) => item.id === tab.id);
  if (index >= 0) {
    const current = tabs[index]!;
    const next = {
      ...current,
      ...tab,
      // A file that the user opened stays, also while the agent edits it.
      ...(tab.kind === "file" && {
        preview: Boolean(current.preview && tab.preview),
      }),
    };
    return tabs.map((item, position) => (position === index ? next : item));
  }
  if (tab.preview) {
    const preview = tabs.findIndex((item) => item.preview);
    if (preview >= 0) {
      return tabs.map((item, position) => (position === preview ? tab : item));
    }
  }
  return [...tabs, tab];
}

/** The tab that takes over when `id` closes: the one to its right, else to its left. */
export function neighbourOf(
  tabs: readonly WorkbenchTab[],
  id: string,
): WorkbenchTab | null {
  const index = tabs.findIndex((tab) => tab.id === id);
  if (index < 0) return tabs.at(-1) ?? null;
  return tabs[index + 1] ?? tabs[index - 1] ?? null;
}

function isTab(value: unknown): value is WorkbenchTab {
  if (typeof value !== "object" || value === null) return false;
  const tab = value as Partial<WorkbenchTab>;
  return (
    typeof tab.id === "string" &&
    WORKBENCH_TAB_KINDS.some((kind) => kind === tab.kind) &&
    (tab.kind !== "file" || typeof tab.artifact === "string") &&
    (tab.runId == null || typeof tab.runId === "string") &&
    (tab.path == null || typeof tab.path === "string")
  );
}

type StoredThreads = Record<string, StoredWorkbench>;

function readAll(owner: string): StoredThreads {
  try {
    const parsed: unknown = JSON.parse(
      window.localStorage.getItem(`${STORAGE_PREFIX}:${owner}`) ?? "{}",
    );
    return typeof parsed === "object" && parsed !== null
      ? (parsed as StoredThreads)
      : {};
  } catch {
    return {};
  }
}

export function readStoredWorkbench(
  owner: string,
  threadId: string,
): StoredWorkbench | null {
  const stored: unknown = readAll(owner)[threadId];
  if (typeof stored !== "object" || stored === null) return null;
  const { tabs, active, open } = stored as Partial<StoredWorkbench>;
  if (!Array.isArray(tabs)) return null;
  return {
    tabs: tabs.filter(isTab),
    active: typeof active === "string" ? active : null,
    open: open === true,
  };
}

/** Kept for the threads used last. Details and workers hold live content, so they are not kept. */
export function storeWorkbench(
  owner: string,
  threadId: string,
  state: StoredWorkbench,
) {
  const tabs = state.tabs
    .filter((tab) => tab.kind !== "details" && tab.kind !== "worker")
    // The message behind a `write-file:` address may not be loaded next time.
    .map((tab) =>
      tab.kind === "file" ? { ...tab, artifact: filePathOfTab(tab) } : tab,
    )
    .slice(-MAX_TABS);
  const threads = Object.entries(readAll(owner))
    .filter(([id]) => id !== threadId)
    .slice(-(MAX_THREADS - 1));
  if (tabs.length > 0) threads.push([threadId, { ...state, tabs }]);
  try {
    window.localStorage.setItem(
      `${STORAGE_PREFIX}:${owner}`,
      JSON.stringify(Object.fromEntries(threads)),
    );
  } catch {
    // Browser storage can be disabled or full; the panel must keep working.
  }
}
