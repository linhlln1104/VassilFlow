import { CalendarClockIcon } from "lucide-react";
import Link from "next/link";

import { Button } from "@/components/ui/button";
import { useI18n } from "@/core/i18n/hooks";

export function ThreadScheduledTasksLink({ threadId }: { threadId: string }) {
  const { t } = useI18n();
  return (
    <Button
      className="text-muted-foreground hover:text-foreground"
      variant="ghost"
      size="sm"
      asChild
    >
      <Link
        href={`/workspace/scheduled-tasks?thread_id=${encodeURIComponent(threadId)}`}
      >
        <CalendarClockIcon />
        <span className="sr-only sm:not-sr-only">
          {t.sidebar.scheduledTasks}
        </span>
      </Link>
    </Button>
  );
}
