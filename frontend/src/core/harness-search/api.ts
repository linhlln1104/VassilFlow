import {
  GatewayApiError,
  parseGatewayApiError,
  throwGatewayApiError,
} from "@/core/api/errors";
import { fetch } from "@/core/api/fetcher";
import { getBackendBaseURL } from "@/core/config";

import type {
  ExperimentCreatePayload,
  ExperimentList,
  ExperimentRecord,
  ExperimentSummary,
  Lesson,
  RolloutDetail,
} from "./types";

const JSON_HEADERS = { "Content-Type": "application/json" };

function searchUrl(path: string): string {
  return `${getBackendBaseURL()}/api/harness-search${path}`;
}

function experimentUrl(experimentId: string, suffix = ""): string {
  return searchUrl(`/experiments/${encodeURIComponent(experimentId)}${suffix}`);
}

async function readJson<T>(response: Response, fallback: string): Promise<T> {
  if (!response.ok) {
    await throwGatewayApiError(response, `${fallback}: ${response.statusText}`);
  }
  return (await response.json()) as T;
}

/**
 * The conversation changed the same files since the experiment started. The
 * server checks this before it writes, so nothing reached the conversation.
 */
export class FilesChangedError extends GatewayApiError {
  readonly files: string[];

  constructor(message: string, status: number, files: string[]) {
    super({
      message,
      status,
      code: "files_changed",
      params: {},
      rawMessage: message,
    });
    this.name = "FilesChangedError";
    this.files = files;
  }
}

export async function fetchExperiments(): Promise<ExperimentList> {
  const body = await readJson<Partial<ExperimentList>>(
    await fetch(searchUrl("/experiments")),
    "Failed to load the improvements",
  );
  return {
    experiments: Array.isArray(body.experiments) ? body.experiments : [],
    busy: body.busy === true,
  };
}

export async function fetchExperiment(
  experimentId: string,
): Promise<ExperimentRecord> {
  return readJson<ExperimentRecord>(
    await fetch(experimentUrl(experimentId)),
    "Failed to load the improvement",
  );
}

export async function startExperiment(
  payload: ExperimentCreatePayload,
): Promise<ExperimentSummary> {
  return readJson<ExperimentSummary>(
    await fetch(searchUrl("/experiments"), {
      method: "POST",
      headers: JSON_HEADERS,
      body: JSON.stringify(payload),
    }),
    "Failed to start the improvement",
  );
}

export async function fetchRollout(
  experimentId: string,
  label: string,
): Promise<RolloutDetail> {
  const body = await readJson<RolloutDetail>(
    await fetch(
      experimentUrl(experimentId, `/rollouts/${encodeURIComponent(label)}`),
    ),
    "Failed to load the result",
  );
  return { ...body, files: Array.isArray(body.files) ? body.files : [] };
}

export async function acceptResult(
  experimentId: string,
  label: string,
  allowIncomplete = false,
): Promise<ExperimentSummary> {
  const response = await fetch(experimentUrl(experimentId, "/accept"), {
    method: "POST",
    headers: JSON_HEADERS,
    body: JSON.stringify(
      allowIncomplete ? { label, allow_incomplete: true } : { label },
    ),
  });
  if (response.ok) return (await response.json()) as ExperimentSummary;
  const body: unknown = await response.json().catch(() => ({}));
  const error = parseGatewayApiError(
    body,
    response.status,
    `Failed to accept the result: ${response.statusText}`,
  );
  if (error.code === "files_changed") {
    const files = (body as { detail?: { files?: unknown } }).detail?.files;
    throw new FilesChangedError(
      error.message,
      error.status,
      Array.isArray(files)
        ? files.filter((path): path is string => typeof path === "string")
        : [],
    );
  }
  throw error;
}

export async function declineResult(
  experimentId: string,
): Promise<ExperimentSummary> {
  return readJson<ExperimentSummary>(
    await fetch(experimentUrl(experimentId, "/decline"), { method: "POST" }),
    "Failed to decline the result",
  );
}

export async function cancelExperiment(experimentId: string): Promise<void> {
  await readJson<unknown>(
    await fetch(experimentUrl(experimentId, "/cancel"), { method: "POST" }),
    "Failed to stop the improvement",
  );
}

/** Removes its copies, results and run threads; the conversation and the lesson stay. */
export async function deleteExperiment(experimentId: string): Promise<void> {
  const response = await fetch(experimentUrl(experimentId), {
    method: "DELETE",
  });
  if (!response.ok) {
    await throwGatewayApiError(
      response,
      `Failed to delete the improvement: ${response.statusText}`,
    );
  }
}

export async function fetchLessons(
  projectId?: string | null,
): Promise<Lesson[]> {
  const query = projectId
    ? `?${new URLSearchParams({ project_id: projectId })}`
    : "";
  const body = await readJson<{ lessons?: Lesson[] }>(
    await fetch(searchUrl(`/lessons${query}`)),
    "Failed to load the lessons",
  );
  return Array.isArray(body.lessons) ? body.lessons : [];
}

export async function deleteLesson(lessonId: string): Promise<void> {
  const response = await fetch(
    searchUrl(`/lessons/${encodeURIComponent(lessonId)}`),
    { method: "DELETE" },
  );
  if (!response.ok) {
    await throwGatewayApiError(
      response,
      `Failed to remove the lesson: ${response.statusText}`,
    );
  }
}
