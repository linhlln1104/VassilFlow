import { ScrollArea } from "@/components/ui/scroll-area";
import { cn } from "@/lib/utils";

/**
 * The content of a workspace page. Every page takes the full width with the
 * same gutters, so that nothing shifts between two sections of the sidebar.
 * Conversations are the exception: they keep a reading column.
 */
export function WorkspacePage({
  className,
  ...props
}: React.ComponentProps<"div">) {
  return (
    <div
      className={cn(
        "flex w-full min-w-0 flex-col gap-4 px-4 py-5 sm:px-6",
        className,
      )}
      {...props}
    />
  );
}

/** The title of a page, what it is for, and its main action on the right. */
export function WorkspacePageHeading({
  title,
  description,
  actions,
}: {
  title: React.ReactNode;
  description?: React.ReactNode;
  actions?: React.ReactNode;
}) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-3">
      <div className="flex min-w-0 flex-col gap-1">
        <h1 className="text-2xl font-semibold break-words">{title}</h1>
        {description && (
          <p className="text-muted-foreground text-sm">{description}</p>
        )}
      </div>
      {actions}
    </div>
  );
}

/**
 * The scroll area of a page. Radix lays its content out as a table, which grows
 * with a long title instead of cutting it off, so the content is a block here.
 */
export function WorkspacePageScroll({
  className,
  ...props
}: React.ComponentProps<typeof ScrollArea>) {
  return (
    <ScrollArea
      className={cn(
        "size-full [&>[data-slot=scroll-area-viewport]>div]:block!",
        className,
      )}
      {...props}
    />
  );
}
