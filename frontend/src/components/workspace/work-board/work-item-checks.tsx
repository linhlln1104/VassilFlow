"use client";

import {
  CheckIcon,
  ExternalLinkIcon,
  InfoIcon,
  Loader2Icon,
  PlayIcon,
  TriangleAlertIcon,
} from "lucide-react";
import Link from "next/link";
import { useId, useState, type ReactNode } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { CreateProjectDialog } from "@/components/workspace/projects/create-project-dialog";
import { useI18n } from "@/core/i18n/hooks";
import { useProjects, useProjectsConfig } from "@/core/projects/hooks";
import { excerpt, isItemActive } from "@/core/work-board/board";
import { useRunWorkChecks, useUpdateWorkItem } from "@/core/work-board/hooks";
import type {
  WorkChecks,
  WorkCheckState,
  WorkItem,
  WorkPageError,
  WorkPoint,
} from "@/core/work-board/types";
import { cn } from "@/lib/utils";

import { WorkPointList } from "./work-item-reason";
import { errorDescription, pagesText, testsText } from "./work-item-state";

function CheckRow({
  state,
  children,
}: {
  state: WorkCheckState;
  children: ReactNode;
}) {
  const Icon =
    state === "passed"
      ? CheckIcon
      : state === "failed"
        ? TriangleAlertIcon
        : InfoIcon;
  return (
    <div className="flex min-w-0 items-start gap-1.5">
      <Icon
        aria-hidden
        className={cn(
          "mt-0.5 size-4 shrink-0",
          state === "failed" ? "text-destructive" : "text-muted-foreground",
        )}
      />
      <div className="flex min-w-0 flex-1 flex-col gap-1">{children}</div>
    </div>
  );
}

const settingsPath = (projectId: string) =>
  `/workspace/projects/${encodeURIComponent(projectId)}?tab=settings`;

function SettingsLink({ projectId }: { projectId: string }) {
  const { t } = useI18n();
  return (
    <Button asChild size="sm" variant="outline">
      <Link href={settingsPath(projectId)}>
        <ExternalLinkIcon aria-hidden />
        {t.workBoard.checks.openSettings}
      </Link>
    </Button>
  );
}

function RunButton({ item }: { item: WorkItem }) {
  const { t } = useI18n();
  const c = t.workBoard.checks;
  const run = useRunWorkChecks(item.id);
  const running = run.isRunning || isItemActive(item);
  return (
    <>
      <Button
        type="button"
        size="sm"
        variant="outline"
        disabled={running}
        aria-busy={running}
        onClick={() => run.mutate()}
      >
        {running ? (
          <Loader2Icon aria-hidden className="motion-safe:animate-spin" />
        ) : (
          <PlayIcon aria-hidden />
        )}
        {running ? c.running : c.run}
      </Button>
      {run.error && !running && (
        <p role="alert" className="text-destructive basis-full text-xs">
          {[c.runFailed, errorDescription(run.error)]
            .filter(Boolean)
            .join(": ")}
        </p>
      )}
    </>
  );
}

/**
 * The way out when the item's project decides: pick one, switch it on, then
 * run. The stored reason is from the run, so the project's present setting is
 * read here.
 */
function ProjectFix({ item, pick }: { item: WorkItem; pick: boolean }) {
  const { t } = useI18n();
  const c = t.workBoard.checks;
  const selectId = useId();
  const [createOpen, setCreateOpen] = useState(false);
  const projects = useProjects("active");
  const { data: config } = useProjectsConfig();
  const update = useUpdateWorkItem();
  const active = isItemActive(item);
  const project = projects.data?.find(({ id }) => id === item.project_id);
  const environments = config?.check_environments;
  const on = environments?.some(
    ({ name }) => name === project?.checks?.environment,
  );
  // Without an environment on the server there is no switch to lead to.
  const noEnvironment = config !== undefined && !environments?.length;

  const note = noEnvironment
    ? c.noEnvironment
    : project && on
      ? c.projectOn(project.name)
      : // For a project that was off, the reason above says it already.
        project && pick
        ? c.projectOff(project.name)
        : null;

  const setProject = (project_id: string) =>
    update.mutate(
      { itemId: item.id, payload: { project_id } },
      {
        onError: (error) =>
          toast.error(c.projectFailed, {
            description: errorDescription(error),
          }),
      },
    );

  return (
    <>
      {pick && projects.data && projects.data.length > 0 && (
        <div className="flex min-w-0 flex-col gap-1">
          <label htmlFor={selectId} className="text-xs font-medium">
            {c.pickProject}
          </label>
          <Select
            value={project?.id ?? ""}
            onValueChange={setProject}
            disabled={update.isPending || active}
          >
            <SelectTrigger
              id={selectId}
              size="sm"
              className="w-full max-w-72 min-w-0 *:data-[slot=select-value]:truncate"
              aria-describedby={`${selectId}-hint`}
            >
              <SelectValue placeholder={c.pickProject} />
            </SelectTrigger>
            <SelectContent>
              {projects.data.map(({ id, name }) => (
                <SelectItem key={id} value={id}>
                  {name}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
          <p id={`${selectId}-hint`} className="text-muted-foreground text-xs">
            {c.pickProjectHint}
          </p>
        </div>
      )}
      {pick && projects.data?.length === 0 && (
        <div className="flex flex-wrap items-center gap-2">
          <span>{c.noProjects}</span>
          <Button
            type="button"
            size="sm"
            variant="outline"
            disabled={update.isPending || active}
            onClick={() => setCreateOpen(true)}
          >
            {t.projects.newProject}
          </Button>
        </div>
      )}
      {/* Outside the branch above: a new project ends that branch. */}
      {pick && (
        <CreateProjectDialog
          open={createOpen}
          onOpenChange={setCreateOpen}
          onCreated={({ id }) => setProject(id)}
        />
      )}
      {item.project_id && (
        <>
          {note && <p>{note}</p>}
          <div className="flex flex-wrap items-center gap-2">
            {!on && !noEnvironment && (
              <SettingsLink projectId={item.project_id} />
            )}
            <RunButton item={item} />
          </div>
        </>
      )}
    </>
  );
}

function PageErrors({ errors }: { errors: readonly WorkPageError[] }) {
  if (errors.length === 0) return null;
  return (
    <ul className="flex min-w-0 flex-col gap-1 text-xs">
      {errors.map(({ page, text }, index) => (
        <li key={index} className="min-w-0">
          <span className="font-mono break-all">{page}</span>
          <span className="text-muted-foreground block break-words whitespace-pre-wrap">
            {excerpt(text, 400)}
          </span>
        </li>
      ))}
    </ul>
  );
}

/** Reasons that can be over by now, so that another run is worth it. */
const RETRY = new Set([
  "unavailable",
  "timeout",
  "missing_library",
  "no_start",
  "before",
]);

/** What the server found when it ran the result, or why it did not. */
export function WorkItemChecks({
  item,
  checks: { tests, pages },
  broken,
}: {
  item: WorkItem;
  checks: WorkChecks;
  /** The points of that run which are not shown elsewhere. */
  broken: readonly WorkPoint[];
}) {
  const { t } = useI18n();
  const c = t.workBoard.checks;
  const ran = tests.state !== "not_run";
  const byProject = !ran && (tests.why === "no_project" || tests.why === "off");
  // The same reason once is enough.
  const page =
    pages && (pages.state !== "not_run" || ran || pages.why !== tests.why)
      ? pages
      : null;
  const pageNotRun = page?.state === "not_run" ? page.why : "";
  const noEntry = pageNotRun === "no_entry" && item.project_id;
  const quiet = (
    [
      // The points name them too, where they are listed.
      ...(broken.length > 0 ? [] : (["failedTests"] as const)),
      "missing",
      "offline",
      "unclear",
      "unstable",
      "removed",
      "skipped",
      "oldFailures",
    ] as const
  ).filter((key) => tests[key].length > 0);
  return (
    <section
      aria-label={t.workBoard.history.checks}
      data-testid="work-checks"
      className="flex min-w-0 flex-col gap-2 rounded-md border p-3"
    >
      {(ran || (page && page.state !== "not_run")) && (
        <h4 className="font-medium">{c.title}</h4>
      )}
      <CheckRow state={tests.state}>
        <p className="break-words">
          {ran && `${c.tests}: `}
          {/* The item got a project since that run. */}
          {tests.why === "no_project" && item.project_id
            ? t.workBoard.result.notRun
            : testsText(tests, t)}
          {ran && tests.folder && (
            <span className="text-muted-foreground font-mono text-xs break-all">
              {" "}
              {tests.folder}
            </span>
          )}
        </p>
        {quiet.map((key) => (
          <p key={key} className="text-muted-foreground text-xs break-words">
            {c[key](tests[key].length, excerpt(tests[key].join(", "), 300))}
          </p>
        ))}
        {byProject && (
          <ProjectFix item={item} pick={tests.why === "no_project"} />
        )}
      </CheckRow>
      {page && (
        <CheckRow state={page.state}>
          <p className="break-words">
            {c.pages}: {pagesText(page, t)}
          </p>
          <PageErrors errors={page.problems} />
          {page.unsure.length > 0 && page.state !== "not_run" && (
            <p className="text-muted-foreground text-xs">{c.pagesUnsure}</p>
          )}
          <PageErrors errors={page.unsure} />
          {page.old.length > 0 && (
            <p className="text-muted-foreground text-xs">{c.pagesOld}</p>
          )}
          <PageErrors errors={page.old} />
        </CheckRow>
      )}
      {broken.length > 0 && <WorkPointList points={broken} />}
      {!byProject &&
        (RETRY.has(pageNotRun) ||
          (!ran && RETRY.has(tests.why)) ||
          noEntry) && (
          <div className="flex flex-wrap items-center gap-2">
            {noEntry && item.project_id && (
              <SettingsLink projectId={item.project_id} />
            )}
            <RunButton item={item} />
          </div>
        )}
    </section>
  );
}
