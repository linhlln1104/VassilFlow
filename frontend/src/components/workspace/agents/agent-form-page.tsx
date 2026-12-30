"use client";

import { ArrowLeftIcon, MessageSquareIcon } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import {
  Empty,
  EmptyContent,
  EmptyDescription,
  EmptyHeader,
  EmptyTitle,
} from "@/components/ui/empty";
import { Skeleton } from "@/components/ui/skeleton";
import {
  WorkspaceBody,
  WorkspaceContainer,
  WorkspaceHeader,
} from "@/components/workspace/workspace-container";
import {
  WorkspacePage,
  WorkspacePageHeading,
} from "@/components/workspace/workspace-page";
import { exportAgentPackage } from "@/core/agents/api";
import { useAgentDefinition, useAgents } from "@/core/agents/hooks";
import { namesOfCopies } from "@/core/agents/naming";
import type { Agent, PortableAgentDefinition } from "@/core/agents/types";
import { useI18n } from "@/core/i18n/hooks";

import { AGENTS_PATH, AgentForm } from "./agent-form";

const BLANK: Agent = {
  name: "",
  description: "",
  model: null,
  tool_groups: null,
  skills: null,
};

function FormFrame({
  title,
  actions,
  children,
}: {
  title: string;
  actions?: React.ReactNode;
  children: React.ReactNode;
}) {
  const { t } = useI18n();
  useEffect(() => {
    document.title = `${title} - ${t.pages.appName}`;
  }, [t.pages.appName, title]);
  return (
    <WorkspaceContainer>
      <WorkspaceHeader />
      <WorkspaceBody>
        <WorkspacePage className="pb-0">
          <WorkspacePageHeading
            title={
              <span className="flex items-center gap-2">
                <Button
                  asChild
                  variant="ghost"
                  size="icon-sm"
                  className="-ml-2 shrink-0"
                >
                  <Link
                    href={AGENTS_PATH}
                    aria-label={t.agents.form.backToList}
                  >
                    <ArrowLeftIcon />
                  </Link>
                </Button>
                <span className="min-w-0 break-words">{title}</span>
              </span>
            }
            actions={actions}
          />
        </WorkspacePage>
        <div className="flex min-h-0 w-full flex-1 flex-col">{children}</div>
      </WorkspaceBody>
    </WorkspaceContainer>
  );
}

function FormSkeleton() {
  return (
    <div className="flex w-full flex-col gap-6 px-4 py-5 sm:px-6">
      <Skeleton className="h-9 w-full" />
      <Skeleton className="h-16 w-full" />
      <Skeleton className="h-64 w-full" />
    </div>
  );
}

function FormProblem({ title, detail }: { title: string; detail?: string }) {
  const { t } = useI18n();
  return (
    <Empty role="alert" className="border-0">
      <EmptyHeader>
        <EmptyTitle>{title}</EmptyTitle>
        {detail && <EmptyDescription>{detail}</EmptyDescription>}
      </EmptyHeader>
      <EmptyContent>
        <Button asChild variant="outline">
          <Link href={AGENTS_PATH}>{t.agents.form.backToList}</Link>
        </Button>
      </EmptyContent>
    </Empty>
  );
}

/** The form for a new agent, or for a copy of the agent `copyOf`. */
export function CreateAgentPage({ copyOf }: { copyOf?: string }) {
  const { t } = useI18n();
  const f = t.agents.form;
  const { agents, isLoading } = useAgents();
  const [source, setSource] = useState<PortableAgentDefinition | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    if (!copyOf) return;
    let current = true;
    setSource(null);
    setError(null);
    // The package holds the instructions and whether the agent keeps a memory.
    exportAgentPackage(copyOf).then(
      (found) => current && setSource(found.agent),
      (reason: unknown) =>
        current &&
        setError(reason instanceof Error ? reason.message : String(reason)),
    );
    return () => {
      current = false;
    };
  }, [copyOf]);

  if (!copyOf)
    return (
      <FormFrame
        title={f.createTitle}
        actions={
          <Button asChild variant="ghost" size="sm">
            <Link href={`${AGENTS_PATH}/new/chat`}>
              <MessageSquareIcon />
              {f.byChat}
            </Link>
          </Button>
        }
      >
        <AgentForm agent={BLANK} saved={false} />
      </FormFrame>
    );

  const sourceName = source?.display_name?.trim()
    ? source.display_name
    : copyOf;
  return (
    <FormFrame title={f.copyTitle(sourceName)}>
      {error !== null ? (
        <FormProblem title={f.loadFailed} detail={error} />
      ) : source === null || isLoading ? (
        <FormSkeleton />
      ) : (
        <AgentForm
          key={copyOf}
          agent={{
            ...BLANK,
            ...source,
            display_name: namesOfCopies(sourceName, 1, agents)[0]!.displayName,
          }}
          saved={false}
          copyOf={copyOf}
          memoryEnabled={source.memory_enabled !== false}
        />
      )}
    </FormFrame>
  );
}

export function EditAgentPage({ name }: { name: string }) {
  const { t } = useI18n();
  const f = t.agents.form;
  const { agent, isLoading } = useAgentDefinition(name);
  return (
    <FormFrame title={f.editTitle}>
      {isLoading ? (
        <FormSkeleton />
      ) : !agent ? (
        <FormProblem title={f.notFound} detail={name} />
      ) : agent.product?.management.can_edit === false ? (
        <FormProblem title={f.readOnly} detail={agent.product.display_name} />
      ) : (
        <AgentForm key={agent.name} agent={agent} saved />
      )}
    </FormFrame>
  );
}
