"use client";

import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { ArtifactFilePreview } from "@/components/workspace/artifacts/artifact-file-preview";
import { PluginArtifactPreview } from "@/components/workspace/artifacts/plugin-artifact-preview";
import { WorkspaceDiff } from "@/components/workspace/changes/workspace-change-panel";
import { useStandaloneArtifactContent } from "@/core/artifacts/hooks";
import { urlOfArtifact } from "@/core/artifacts/utils";
import {
  needsIsolatedPreview,
  resolveArtifactViewerLanguage,
} from "@/core/artifacts/viewer";
import { sandboxPath } from "@/core/harness-search/experiment";
import { useRollout } from "@/core/harness-search/hooks";
import type { Rollout } from "@/core/harness-search/types";
import { useI18n } from "@/core/i18n/hooks";
import {
  canBrowserPreviewFile,
  getFileExtension,
  getFileName,
} from "@/core/utils/files";

import { errorDescription } from "./improve-page-frame";

const RENDERED = new Set(["html", "svg", "markdown", "csv", "tsv"]);

function Note({ children }: { children: React.ReactNode }) {
  return <p className="text-muted-foreground p-4 text-sm">{children}</p>;
}

function TextPreview({
  filepath,
  threadId,
  language,
}: {
  filepath: string;
  threadId: string;
  language: string;
}) {
  const { t } = useI18n();
  const { content, url, svgImageUrl, truncated, error } =
    useStandaloneArtifactContent({ filepath, threadId });
  if (error) return <Note>{t.artifactPreview.previewFailed}</Note>;
  if (content === undefined) return <Note>{t.common.loading}</Note>;
  // A page that is cut off may not be rendered as one.
  if (
    !RENDERED.has(language) ||
    (truncated && needsIsolatedPreview(language))
  ) {
    return (
      <pre className="size-full overflow-auto p-4 font-mono text-xs break-words whitespace-pre-wrap">
        {content}
      </pre>
    );
  }
  return (
    <ArtifactFilePreview
      content={content}
      svgImageUrl={svgImageUrl}
      language={language}
      scrollKey={`${threadId}:${filepath}`}
      artifact={{ filepath, threadId }}
      truncated={truncated}
      url={url}
    />
  );
}

/** A file as a run left it, in the run's own thread. */
export function RunFilePreview({
  path,
  rollout,
}: {
  path: string;
  rollout: Rollout;
}) {
  const filepath = sandboxPath(path);
  const threadId = rollout.thread_id;
  const language = resolveArtifactViewerLanguage(filepath);
  if (language !== null) {
    return (
      <TextPreview
        filepath={filepath}
        threadId={threadId}
        language={language}
      />
    );
  }
  if (canBrowserPreviewFile(filepath)) {
    return (
      <iframe
        className="size-full"
        // As in the artifact panel: Chromium blocks its PDF viewer in a sandbox.
        sandbox={getFileExtension(filepath) === "pdf" ? undefined : ""}
        src={urlOfArtifact({ filepath, threadId })}
        title={getFileName(filepath)}
      />
    );
  }
  return <PluginArtifactPreview filepath={filepath} threadId={threadId} />;
}

/** What a run changed in a file, line by line. */
export function RunFileChanges({
  experimentId,
  path,
  rollout,
}: {
  experimentId: string;
  path: string;
  rollout: Rollout;
}) {
  const { t } = useI18n();
  const copy = t.improve.run;
  const query = useRollout(experimentId, rollout.label);
  if (query.isError) {
    return (
      <div role="alert" className="flex flex-col items-start gap-2 p-4 text-sm">
        <p className="text-destructive break-words">
          {copy.loadFailed} {errorDescription(query.error)}
        </p>
        <Button variant="outline" size="sm" onClick={() => query.refetch()}>
          {t.improve.retry}
        </Button>
      </div>
    );
  }
  if (!query.data) return <Skeleton className="m-4 h-11" />;
  const file = query.data.files.find((entry) => entry.path === path);
  if (!file?.diff) return <Note>{copy.noDiff}</Note>;
  return (
    <div className="size-full overflow-auto">
      <WorkspaceDiff diff={file.diff} />
      {file.diff_cut && <Note>{copy.diffCut}</Note>}
    </div>
  );
}
