"use client";

import Link from "next/link";

import { BreadcrumbItem, BreadcrumbPage } from "@/components/ui/breadcrumb";
import { Button } from "@/components/ui/button";
import {
  WorkspaceBody,
  WorkspaceContainer,
  WorkspaceHeader,
} from "@/components/workspace/workspace-container";
import {
  WorkspacePage,
  WorkspacePageHeading,
} from "@/components/workspace/workspace-page";
import { useFrontendExtensions } from "@/core/extensions/hooks";
import { pluginPages, pluginPageTitle } from "@/core/extensions/pages";
import { useI18n } from "@/core/i18n/hooks";

import { PluginSurfaces } from "./plugin-surfaces";

export function PluginPage({
  namespace,
  surfaceId,
}: {
  namespace: string;
  surfaceId: string;
}) {
  const query = useFrontendExtensions();
  const { locale, t } = useI18n();
  const page = pluginPages(query.data ?? []).find(
    ({ contribution, surface }) =>
      contribution.namespace === namespace && surface.id === surfaceId,
  );
  const title = page
    ? pluginPageTitle(page.surface, locale)
    : t.extensions.pageUnavailable;
  return (
    <WorkspaceContainer>
      <WorkspaceHeader>
        <BreadcrumbItem className="min-w-0">
          <BreadcrumbPage className="truncate">{title}</BreadcrumbPage>
        </BreadcrumbItem>
      </WorkspaceHeader>
      <WorkspaceBody className="overflow-y-auto">
        <WorkspacePage>
          {query.isPending ? (
            <p role="status">{t.extensions.pageLoading}</p>
          ) : (
            <>
              <WorkspacePageHeading title={title} />
              {page ? (
                <PluginSurfaces
                  slot="page"
                  namespace={namespace}
                  surfaceId={surfaceId}
                />
              ) : (
                <div className="space-y-4">
                  <p>{t.extensions.pageUnavailableHint}</p>
                  <Button
                    variant="outline"
                    onClick={() => window.location.reload()}
                  >
                    {t.extensions.reload}
                  </Button>
                  <Button variant="ghost" asChild>
                    <Link href="/workspace/capabilities?tab=extensions">
                      {t.extensions.viewAll}
                    </Link>
                  </Button>
                </div>
              )}
            </>
          )}
        </WorkspacePage>
      </WorkspaceBody>
    </WorkspaceContainer>
  );
}
