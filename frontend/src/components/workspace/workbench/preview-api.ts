import { throwGatewayApiError } from "@/core/api/errors";
import { fetch } from "@/core/api/fetcher";
import { getBackendBaseURL } from "@/core/config";

export interface PreviewProgram {
  folder: string;
  /** `module:app`, or `static` for plain pages. */
  entry: string;
}

export type PreviewEnd =
  | "stopped"
  | "replaced"
  | "idle"
  | "exited"
  | "start"
  | "slow"
  | "too_large"
  | "files"
  | "browser"
  | "failed";

export interface PreviewRun extends PreviewProgram {
  id: string;
  thread_id: string;
  state: "starting" | "running" | "ended";
  reason: PreviewEnd | null;
  path: string;
  title: string;
}

export interface PreviewStatus {
  lacks: "environment" | "browser" | "files" | "workers" | null;
  programs: PreviewProgram[];
  /** The user's current or last run, which may belong to another thread. */
  run: PreviewRun | null;
  /** The program's files changed since this conversation's run took its copy. */
  outdated: boolean;
}

export interface PreviewOutput {
  log: string;
  errors: string[];
}

function previewURL(threadId: string) {
  return `${getBackendBaseURL()}/api/threads/${encodeURIComponent(threadId)}/preview`;
}

export function previewQueryKey(threadId: string) {
  return ["thread-preview", threadId] as const;
}

async function readJSON<T>(response: Response): Promise<T> {
  if (!response.ok) {
    await throwGatewayApiError(response, `HTTP ${response.status}`);
  }
  return (await response.json()) as T;
}

export async function loadPreview(threadId: string, signal?: AbortSignal) {
  return readJSON<PreviewStatus>(await fetch(previewURL(threadId), { signal }));
}

export async function loadPreviewOutput(
  threadId: string,
  signal?: AbortSignal,
) {
  return readJSON<PreviewOutput>(
    await fetch(`${previewURL(threadId)}/output`, { signal }),
  );
}

export async function startPreview(threadId: string, program: PreviewProgram) {
  return readJSON<PreviewRun>(
    await fetch(previewURL(threadId), {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ folder: program.folder, entry: program.entry }),
    }),
  );
}

/** End the conversation's running program. It ends by itself later when this fails. */
export async function stopPreview(threadId: string): Promise<void> {
  await fetch(previewURL(threadId), { method: "DELETE" }).catch(
    () => undefined,
  );
}

export function previewStreamURL(threadId: string, runId: string): string {
  const origin = getBackendBaseURL() || window.location.origin;
  return `${origin.replace(/^http/i, "ws")}/api/threads/${encodeURIComponent(threadId)}/preview/stream?run=${encodeURIComponent(runId)}`;
}
