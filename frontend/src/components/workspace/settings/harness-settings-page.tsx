"use client";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { type HarnessSettings } from "@/core/features/api";
import { useHarnessSettings } from "@/core/features/hooks";
import { useI18n } from "@/core/i18n/hooks";

import { SettingsSection } from "./settings-section";

type Row = { label: string; value: string; on: boolean };

export function harnessRows(
  settings: HarnessSettings,
  copy: ReturnType<typeof useI18n>["t"]["settings"]["harness"],
): Row[] {
  const onOff = (on: boolean): Row["value"] => (on ? copy.on : copy.off);
  const rearm = settings.compactionRearmFraction;
  return [
    {
      label: copy.rows.progressGuard,
      value: onOff(settings.progressGuard),
      on: settings.progressGuard,
    },
    {
      label: copy.rows.stepBudget,
      value: onOff(settings.stepBudget),
      on: settings.stepBudget,
    },
    {
      label: copy.rows.compactionRearm,
      value:
        rearm === null
          ? copy.rearmOff
          : copy.rearmValue(Math.round(rearm * 100)),
      on: rearm !== null,
    },
    {
      label: copy.rows.handoffSections,
      value: onOff(settings.handoffSections),
      on: settings.handoffSections,
    },
    {
      label: copy.rows.writeCheck,
      value: onOff(settings.writeCheck),
      on: settings.writeCheck,
    },
    {
      label: copy.rows.runVerdict,
      value: onOff(settings.runVerdict),
      on: settings.runVerdict,
    },
    {
      label: copy.rows.judge,
      value: onOff(settings.judge),
      on: settings.judge,
    },
    {
      label: copy.rows.dataPolicy,
      value:
        settings.dataPolicy === "local_only"
          ? copy.dataPolicyLocalOnly
          : copy.dataPolicyAny,
      on: settings.dataPolicy === "local_only",
    },
    {
      label: copy.rows.modelRouting,
      value: onOff(settings.modelRouting),
      on: settings.modelRouting,
    },
    {
      label: copy.rows.autoDelegate,
      value: onOff(settings.autoDelegate),
      on: settings.autoDelegate,
    },
    {
      label: copy.rows.parallelSubtasks,
      value:
        settings.parallelSubtasks > 1
          ? copy.parallelSubtasksValue(settings.parallelSubtasks)
          : copy.parallelSubtasksOff,
      on: settings.parallelSubtasks > 1,
    },
    {
      label: copy.rows.harnessSearch,
      value: onOff(settings.harnessSearch),
      on: settings.harnessSearch,
    },
    {
      label: copy.rows.harnessApplyApproved,
      value: onOff(settings.harnessApplyApproved),
      on: settings.harnessApplyApproved,
    },
  ];
}

export function HarnessSettingsPage() {
  const { t } = useI18n();
  const copy = t.settings.harness;
  const { settings, isLoading, isError, refetch } = useHarnessSettings();

  return (
    <SettingsSection title={copy.title} description={copy.description}>
      {isLoading ? (
        <p role="status" className="text-muted-foreground text-sm">
          {t.common.loading}
        </p>
      ) : isError ? (
        <div className="flex items-center gap-3 text-sm">
          <span className="text-destructive">{copy.loadFailed}</span>
          <Button size="sm" variant="outline" onClick={() => void refetch()}>
            {copy.retry}
          </Button>
        </div>
      ) : settings === null ? (
        <p className="text-muted-foreground text-sm">{copy.unavailable}</p>
      ) : (
        <div className="space-y-4">
          <dl className="divide-y rounded-lg border">
            {harnessRows(settings, copy).map((row) => (
              <div
                key={row.label}
                className="flex items-center justify-between gap-4 px-4 py-3 text-sm"
              >
                <dt>{row.label}</dt>
                <dd>
                  <Badge variant={row.on ? "default" : "secondary"}>
                    {row.value}
                  </Badge>
                </dd>
              </div>
            ))}
          </dl>
          <p className="text-muted-foreground text-xs">{copy.readOnly}</p>
        </div>
      )}
    </SettingsSection>
  );
}
