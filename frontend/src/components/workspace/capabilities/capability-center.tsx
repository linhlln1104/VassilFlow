"use client";

import { BlocksIcon, PuzzleIcon, SearchIcon, SparklesIcon } from "lucide-react";
import dynamic from "next/dynamic";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useRef, useState, useSyncExternalStore } from "react";

import { Input } from "@/components/ui/input";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  WorkspaceBody,
  WorkspaceContainer,
  WorkspaceHeader,
} from "@/components/workspace/workspace-container";
import {
  WorkspacePage,
  WorkspacePageHeading,
} from "@/components/workspace/workspace-page";
import { useI18n } from "@/core/i18n/hooks";

const PluginGallery = dynamic(() =>
  import("./plugin-gallery").then((module) => module.PluginGallery),
);
const ExtensionGallery = dynamic(() =>
  import("./extension-gallery").then((module) => module.ExtensionGallery),
);
const SkillGallery = dynamic(() =>
  import("./skill-gallery").then((module) => module.SkillGallery),
);

// Do not accept search input before React can update the directory. A replayed
// change on blur can move the install button between pointerdown and click.
const subscribeHydration = () => () => undefined;
const clientHydrated = () => true;
const serverHydrated = () => false;

// Scrolls only the strip. scrollIntoView would also move the page, pulling it
// back up if the strip resizes after the user has scrolled past it.
function revealActiveTab(strip: HTMLElement) {
  const tab = strip.querySelector('[role="tab"][data-state="active"]');
  if (!tab) return;
  const tabBox = tab.getBoundingClientRect();
  const stripBox = strip.getBoundingClientRect();
  if (tabBox.left < stripBox.left) {
    strip.scrollLeft -= Math.ceil(stripBox.left - tabBox.left);
  } else if (tabBox.right > stripBox.right) {
    strip.scrollLeft += Math.ceil(tabBox.right - stripBox.right);
  }
}

export function CapabilityCenter() {
  const hydrated = useSyncExternalStore(
    subscribeHydration,
    clientHydrated,
    serverHydrated,
  );
  const { t } = useI18n();
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const requestedTab = params.get("tab");
  const tab =
    requestedTab === "skills"
      ? "skills"
      : requestedTab === "extensions"
        ? "extensions"
        : "plugins";
  // The detail view shows one extension, so there is no directory to filter.
  const showSearch = !(tab === "extensions" && params.get("extension"));
  const [query, setQuery] = useState("");
  // The tab strip scrolls on narrow screens. Keep the active tab visible when
  // the tab changes or the strip resizes, and leave manual swipes alone.
  const tabsRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const strip = tabsRef.current;
    if (!strip) return;
    // A new observation reports the current size at once, covering tab changes.
    const observer = new ResizeObserver(() => revealActiveTab(strip));
    observer.observe(strip);
    return () => observer.disconnect();
  }, [tab]);
  function changeTab(value: string) {
    setQuery("");
    router.replace(`${pathname}?tab=${value}`, { scroll: false });
  }
  return (
    <WorkspaceContainer>
      <WorkspaceHeader />
      <WorkspaceBody className="overflow-y-auto">
        <WorkspacePage>
          <WorkspacePageHeading
            title={t.capabilities.title}
            description={t.capabilities.description}
          />
          <div className="flex flex-wrap items-center justify-between gap-3">
            <Tabs
              ref={tabsRef}
              value={tab}
              onValueChange={changeTab}
              className="max-w-full overflow-x-auto [scrollbar-width:none] [&::-webkit-scrollbar]:hidden"
            >
              <TabsList>
                <TabsTrigger value="plugins">
                  <BlocksIcon />
                  {t.capabilities.toolsAndIntegrations}
                </TabsTrigger>
                <TabsTrigger value="skills">
                  <SparklesIcon />
                  {t.capabilities.skills}
                </TabsTrigger>
                <TabsTrigger value="extensions">
                  <PuzzleIcon />
                  {t.extensions.title}
                </TabsTrigger>
              </TabsList>
            </Tabs>
            {showSearch && (
              <div className="relative w-full sm:w-80">
                <SearchIcon className="text-muted-foreground pointer-events-none absolute top-2.5 left-3 size-4" />
                <Input
                  disabled={!hydrated}
                  className="pl-9"
                  aria-label={
                    tab === "extensions"
                      ? t.extensions.search
                      : tab === "skills"
                        ? t.capabilities.searchSkills
                        : t.capabilities.searchPlugins
                  }
                  placeholder={
                    tab === "extensions"
                      ? t.extensions.search
                      : tab === "skills"
                        ? t.capabilities.searchSkills
                        : t.capabilities.searchPlugins
                  }
                  value={query}
                  onChange={(event) => setQuery(event.target.value)}
                />
              </div>
            )}
          </div>
          {tab === "extensions" ? (
            <ExtensionGallery query={query} />
          ) : tab !== "skills" ? (
            <PluginGallery query={query} />
          ) : (
            <SkillGallery query={query} />
          )}
        </WorkspacePage>
      </WorkspaceBody>
    </WorkspaceContainer>
  );
}
