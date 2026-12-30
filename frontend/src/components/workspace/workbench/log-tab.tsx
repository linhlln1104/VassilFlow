"use client";

import {
  CheckIcon,
  ChevronRightIcon,
  LoaderIcon,
  ScrollTextIcon,
  TriangleAlertIcon,
} from "lucide-react";
import { useMemo, useState } from "react";

import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible";
import {
  Empty,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { useI18n } from "@/core/i18n/hooks";
import {
  collectStepTurns,
  filterStepTurns,
  type Step,
  type StepFilter,
} from "@/core/workbench/steps";

import { WorkspaceDiff } from "../changes/workspace-change-panel";
import { useThread } from "../messages/context";

const FILTERS: readonly StepFilter[] = ["all", "command", "edit", "failed"];

export function LogTab() {
  const { t } = useI18n();
  const { thread } = useThread();
  const [filter, setFilter] = useState<StepFilter>("all");
  const messages = thread.messages;
  const turns = useMemo(() => collectStepTurns(messages), [messages]);
  // Newest request first: that is the one a person asks about.
  const shown = useMemo(
    () => filterStepTurns(turns, filter).reverse(),
    [filter, turns],
  );

  return (
    <div className="flex size-full min-h-0 flex-col">
      <div className="shrink-0 border-b px-3 py-2">
        <ToggleGroup
          type="single"
          size="sm"
          variant="outline"
          value={filter}
          aria-label={t.workbench.log.filter}
          onValueChange={(value) => value && setFilter(value as StepFilter)}
        >
          {FILTERS.map((name) => (
            <ToggleGroupItem key={name} value={name} className="px-2.5 text-xs">
              {t.workbench.log.filters[name]}
            </ToggleGroupItem>
          ))}
        </ToggleGroup>
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto p-3">
        {shown.length === 0 ? (
          <Empty>
            <EmptyHeader>
              <EmptyMedia variant="icon">
                <ScrollTextIcon />
              </EmptyMedia>
              <EmptyTitle>{t.workbench.log.emptyTitle}</EmptyTitle>
              <EmptyDescription>
                {turns.length === 0
                  ? t.workbench.log.emptyDescription
                  : t.workbench.log.noMatch}
              </EmptyDescription>
            </EmptyHeader>
          </Empty>
        ) : (
          <div className="flex flex-col gap-5">
            {shown.map((turn) => (
              <section key={turn.id}>
                <h3
                  className="text-muted-foreground mb-1 truncate text-xs font-medium"
                  title={turn.request}
                >
                  {turn.request || t.workbench.log.earlier}
                </h3>
                <ol className="flex flex-col">
                  {turn.steps.map((step) => (
                    <StepRow key={step.id} step={step} />
                  ))}
                </ol>
              </section>
            ))}
            <p className="text-muted-foreground text-xs">
              {t.workbench.log.loadedOnly}
            </p>
          </div>
        )}
      </div>
    </div>
  );
}

function StepRow({ step }: { step: Step }) {
  const { t } = useI18n();
  const Icon =
    step.state === "running"
      ? LoaderIcon
      : step.state === "failed"
        ? TriangleAlertIcon
        : CheckIcon;
  return (
    <li>
      <Collapsible>
        <CollapsibleTrigger className="group hover:bg-muted/60 focus-visible:ring-ring flex w-full min-w-0 items-center gap-2 rounded-md px-2 py-1.5 text-left text-sm outline-none focus-visible:ring-2">
          <Icon
            role="img"
            aria-label={t.workbench.log.states[step.state]}
            className={
              step.state === "running"
                ? "text-muted-foreground size-4 shrink-0 animate-spin"
                : step.state === "failed"
                  ? "text-destructive size-4 shrink-0"
                  : "text-muted-foreground size-4 shrink-0"
            }
          />
          <span className="flex min-w-0 flex-1 flex-col">
            <span className="truncate">{step.purpose || step.name}</span>
            <span className="text-muted-foreground truncate font-mono text-xs">
              {[step.purpose && step.name, step.subject]
                .filter(Boolean)
                .join(" · ")}
            </span>
          </span>
          <ChevronRightIcon className="text-muted-foreground size-4 shrink-0 transition-transform group-data-[state=open]:rotate-90" />
        </CollapsibleTrigger>
        <CollapsibleContent className="mb-2 ml-8 flex flex-col gap-2">
          {step.kind === "command" && step.subject && (
            <Output text={step.subject} label={t.workbench.log.command} />
          )}
          {step.diff && (
            <div className="overflow-hidden rounded-md border [&>pre]:border-t-0">
              <WorkspaceDiff diff={step.diff} />
            </div>
          )}
          {step.output ? (
            <Output
              text={step.output}
              label={t.workbench.log.output}
              note={step.outputTruncated ? t.workbench.log.cut : undefined}
            />
          ) : (
            <p className="text-muted-foreground text-xs">
              {step.state === "running"
                ? t.workbench.log.waiting
                : t.workbench.log.noOutput}
            </p>
          )}
        </CollapsibleContent>
      </Collapsible>
    </li>
  );
}

function Output({
  text,
  label,
  note,
}: {
  text: string;
  label: string;
  note?: string;
}) {
  return (
    <div>
      <p className="text-muted-foreground mb-1 text-xs">{label}</p>
      <pre className="bg-muted/30 max-h-80 overflow-auto rounded-md border px-3 py-2 font-mono text-xs leading-5 whitespace-pre-wrap">
        {text}
      </pre>
      {note && <p className="text-muted-foreground mt-1 text-xs">{note}</p>}
    </div>
  );
}
