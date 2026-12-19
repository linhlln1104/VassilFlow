import { fetch } from "@/core/api/fetcher";

import { urlOfArtifactArchive } from "./utils";

export interface ArtifactArchiveDownload {
  blob: Blob;
  filename: string;
}

export interface ArtifactArchiveManifest {
  fileCount: number;
}

export const MAX_ARTIFACT_ARCHIVE_FILES = 50;

export class ArtifactRequestError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ArtifactRequestError";
    this.status = status;
  }
}

async function readErrorDetail(response: Response): Promise<string> {
  const data = (await response.json().catch(() => ({}))) as {
    detail?: string;
  };
  return data.detail ?? `HTTP ${response.status}: ${response.statusText}`;
}

export async function downloadArtifactArchive({
  threadId,
  runId,
}: {
  threadId: string;
  runId: string;
}): Promise<ArtifactArchiveDownload> {
  const response = await fetch(urlOfArtifactArchive({ threadId, runId }), {
    method: "POST",
  });
  if (!response.ok) {
    throw new ArtifactRequestError(
      response.status,
      await readErrorDetail(response),
    );
  }
  const disposition = response.headers.get("Content-Disposition") ?? "";
  const filename = /filename="([^"]+)"/.exec(disposition)?.[1];
  return {
    blob: await response.blob(),
    filename: filename ?? `artifacts-${runId}.zip`,
  };
}

export async function getArtifactArchiveManifest({
  threadId,
  runId,
}: {
  threadId: string;
  runId: string;
}): Promise<ArtifactArchiveManifest> {
  const response = await fetch(urlOfArtifactArchive({ threadId, runId }));
  if (!response.ok) {
    throw new ArtifactRequestError(
      response.status,
      await readErrorDetail(response),
    );
  }
  const data = (await response.json()) as { file_count: number };
  return { fileCount: data.file_count };
}
