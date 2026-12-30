import type {
  WorkspaceChangesResponse,
  WorkspaceChangeSummary,
  WorkspaceFileChange,
} from "./types";

export type WorkspaceChangeLineClass =
  | "addition"
  | "context"
  | "deletion"
  | "hunk"
  | "meta";

export function getChangedFileCount(summary: WorkspaceChangeSummary) {
  return (
    summary.created +
    summary.modified +
    summary.deleted +
    summary.symlink_created
  );
}

export function getWorkspaceChangeBadgeLabel(summary: WorkspaceChangeSummary) {
  const count = getChangedFileCount(summary);
  return `${count} ${count === 1 ? "file" : "files"} changed +${summary.additions} -${summary.deletions}`;
}

export function getWorkspaceChangeLineClass(
  line: string,
): WorkspaceChangeLineClass {
  // Unified-diff file headers are "+++ " / "--- " with a trailing space. A bare
  // "+++"/"---" prefix would also match real content lines that begin with those
  // sequences (e.g. an added line "+++foo"), styling them as meta by mistake.
  if (line.startsWith("+++ ") || line.startsWith("--- ")) {
    return "meta";
  }
  if (line.startsWith("@@")) {
    return "hunk";
  }
  if (line.startsWith("+")) {
    return "addition";
  }
  if (line.startsWith("-")) {
    return "deletion";
  }
  return "context";
}

export function sortWorkspaceChanges(files: WorkspaceFileChange[]) {
  // `symlink_created` shares modified's rank: it is a distinct change kind
  // (a symlink replacing a file) that otherwise renders like a modification
  // (see StatusIcon / statusLabel). This `satisfies Record<...>` guard forces
  // every WorkspaceChangeStatus variant to have a rank, so adding a new status
  // without updating this table is a compile error instead of a silent NaN
  // from an unranked lookup (which broke Array#sort's ordering contract).
  const statusRank = {
    created: 0,
    modified: 1,
    symlink_created: 1,
    deleted: 2,
  } satisfies Record<WorkspaceFileChange["status"], number>;

  return [...files].sort((left, right) => {
    const rankDiff = statusRank[left.status] - statusRank[right.status];
    if (rankDiff !== 0) {
      return rankDiff;
    }
    return left.path.localeCompare(right.path);
  });
}

export interface MergedChanges {
  /** The runs that changed something, oldest first. */
  runIds: string[];
  files: WorkspaceFileChange[];
  count: number;
  additions: number;
  deletions: number;
}

/** One list for the runs of a request, given oldest first; a file that several of them changed is in it once. */
export function mergeRunChanges(
  runs: readonly { runId: string; changes: WorkspaceChangesResponse }[],
): MergedChanges {
  const changed = runs.filter(
    ({ changes }) => getChangedFileCount(changes.summary) > 0,
  );
  const byPath = new Map<string, WorkspaceFileChange>();
  let repeated = 0;
  for (const { changes } of changed) {
    for (const file of changes.files) {
      const before = byPath.get(file.path);
      if (before) repeated += 1;
      byPath.set(
        file.path,
        before
          ? {
              ...file,
              status:
                before.status === "created" && file.status !== "deleted"
                  ? "created"
                  : file.status,
              additions: before.additions + file.additions,
              deletions: before.deletions + file.deletions,
            }
          : file,
      );
    }
  }
  const total = (of: (summary: WorkspaceChangeSummary) => number) =>
    changed.reduce((sum, { changes }) => sum + of(changes.summary), 0);
  return {
    runIds: changed.map(({ runId }) => runId),
    files: sortWorkspaceChanges([...byPath.values()]),
    // A long list of files is cut, so the count comes from the summaries.
    count: total(getChangedFileCount) - repeated,
    additions: total((summary) => summary.additions),
    deletions: total((summary) => summary.deletions),
  };
}
