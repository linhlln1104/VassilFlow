"use client";

import { PanelLeftCloseIcon, PanelLeftOpenIcon } from "lucide-react";

import { Button } from "@/components/ui/button";
import { useSidebar } from "@/components/ui/sidebar";
import { useI18n } from "@/core/i18n/hooks";
import { cn } from "@/lib/utils";

export function WorkspaceSidebarTrigger({
  className,
  hideWhenRailVisible = false,
  onClick,
  ...props
}: React.ComponentProps<typeof Button> & { hideWhenRailVisible?: boolean }) {
  const { t } = useI18n();
  const { isMobile, open, openMobile, toggleSidebar } = useSidebar();
  // WorkspaceSidebarFrame keeps the collapsed icon rail (and its own trigger)
  // mounted on phones when the desktop sidebar preference is collapsed.
  if (hideWhenRailVisible && isMobile && !open) return null;
  const expanded = isMobile ? openMobile : open;

  return (
    <Button
      type="button"
      data-sidebar="trigger"
      data-slot="sidebar-trigger"
      variant="ghost"
      size="icon"
      className={cn("size-7 opacity-50 hover:opacity-100", className)}
      {...props}
      aria-expanded={expanded}
      aria-haspopup={isMobile ? "dialog" : undefined}
      onClick={(event) => {
        onClick?.(event);
        if (event.defaultPrevented) return;
        // Touch browsers need an explicit focus target for drawer dismissal.
        if (isMobile && !openMobile) event.currentTarget.focus();
        toggleSidebar();
      }}
    >
      {expanded ? <PanelLeftCloseIcon /> : <PanelLeftOpenIcon />}
      <span className="sr-only">{t.sidebar.toggle}</span>
    </Button>
  );
}
