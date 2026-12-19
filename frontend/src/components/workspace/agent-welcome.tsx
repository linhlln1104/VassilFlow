"use client";

import { type Agent, iconForAgent, productOf } from "@/core/agents";
import { useI18n } from "@/core/i18n/hooks";
import { cn } from "@/lib/utils";

export function AgentWelcome({
  className,
  agent,
  agentName,
  isLoading = false,
}: {
  className?: string;
  agent: Agent | null | undefined;
  agentName: string;
  isLoading?: boolean;
}) {
  const { t } = useI18n();
  const product = agent ? productOf(agent) : null;
  const displayName = product?.display_name ?? agentName;
  const AgentIcon = iconForAgent(product?.icon ?? "bot");
  const description = agent?.description;

  return (
    <div
      className={cn(
        "mx-auto flex w-full flex-col items-center justify-center gap-2 px-8 py-4 text-center",
        className,
      )}
    >
      <div className="bg-primary/10 flex h-12 w-12 items-center justify-center rounded-full">
        <AgentIcon className="text-primary h-6 w-6" />
      </div>
      <div className="text-2xl font-bold">{displayName}</div>
      {description && (
        <p className="text-muted-foreground max-w-sm text-sm">{description}</p>
      )}
      {!isLoading && (!product || product.status === "unavailable") && (
        <p className="text-destructive max-w-sm text-sm">
          {t.agents.launchUnavailable}
        </p>
      )}
      {product?.status === "degraded" && (
        <p className="max-w-sm text-sm text-amber-700 dark:text-amber-300">
          {t.agents.limitedAvailability}
        </p>
      )}
    </div>
  );
}
