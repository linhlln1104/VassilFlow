"use client";

import { ChevronRightIcon } from "lucide-react";

import {
  Collapsible,
  CollapsibleContent,
  CollapsibleTrigger,
} from "@/components/ui/collapsible";
import { cn } from "@/lib/utils";

/** A part of the page that is closed at first. */
export function Fold({
  title,
  children,
  bordered = true,
  className,
  ...props
}: {
  title: string;
  children: React.ReactNode;
  bordered?: boolean;
} & Omit<React.ComponentProps<typeof Collapsible>, "title" | "children">) {
  return (
    <Collapsible
      className={cn("min-w-0", bordered && "rounded-lg border", className)}
      {...props}
    >
      <CollapsibleTrigger
        className={cn(
          "group focus-visible:ring-ring/50 flex min-h-11 w-full items-center gap-2 rounded-lg text-left text-sm font-medium focus-visible:ring-[3px] focus-visible:outline-none",
          bordered
            ? "hover:bg-accent px-4 py-3"
            : "text-muted-foreground hover:text-foreground",
        )}
      >
        <ChevronRightIcon
          aria-hidden
          className="size-4 shrink-0 transition-transform group-data-[state=open]:rotate-90"
        />
        {title}
      </CollapsibleTrigger>
      <CollapsibleContent>{children}</CollapsibleContent>
    </Collapsible>
  );
}
