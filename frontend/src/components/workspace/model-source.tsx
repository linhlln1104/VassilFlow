"use client";

import { CloudIcon, MonitorIcon } from "lucide-react";

import { useI18n } from "@/core/i18n/hooks";
import { modelSource, type ModelSource } from "@/core/models/source";
import type { Model } from "@/core/models/types";
import { cn } from "@/lib/utils";

/** Who serves a model: a provider's name, or that it runs on your own machines. */
export function ModelSourceBadge({
  source,
  count,
  className,
}: {
  source: ModelSource | null;
  count?: number;
  className?: string;
}) {
  const { t } = useI18n();
  if (!source) return null;
  const Icon = source.local ? MonitorIcon : CloudIcon;
  return (
    <span
      className={cn(
        "inline-flex shrink-0 items-center gap-1 rounded-md border px-1.5 py-0.5 text-xs whitespace-nowrap",
        source.local
          ? "bg-secondary text-secondary-foreground"
          : "text-muted-foreground",
        className,
      )}
    >
      <Icon aria-hidden className="size-3" />
      {source.local ? t.modelPicker.sourceLocal : source.provider}
      {count !== undefined && <span className="tabular-nums">{count}</span>}
    </span>
  );
}

/** A model's name with its source behind it. */
export function ModelWithSource({
  name,
  model,
}: {
  name: string;
  model: Pick<Model, "locality" | "provider"> | null | undefined;
}) {
  return (
    <span className="inline-flex min-w-0 items-center gap-2">
      <span className="truncate">{name}</span>
      <ModelSourceBadge source={modelSource(model)} />
    </span>
  );
}
