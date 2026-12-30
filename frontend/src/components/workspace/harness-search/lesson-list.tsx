"use client";

import { useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import { shortTask } from "@/core/harness-search/experiment";
import { useDeleteLesson, useLessons } from "@/core/harness-search/hooks";
import type { Lesson } from "@/core/harness-search/types";
import { useI18n } from "@/core/i18n/hooks";

import { ConfirmDialog } from "./confirm-dialog";
import { Fold } from "./fold";
import { errorDescription } from "./improve-page-frame";

/** Every lesson that later improvements can read, newest first. */
export function LessonList() {
  const { t } = useI18n();
  const copy = t.improve.technical;
  const lessons = useLessons(null);
  const remove = useDeleteLesson();
  const [leaving, setLeaving] = useState<Lesson | null>(null);
  if (!lessons.data?.length) return null;

  // The row leaves the list with the answer, so the result is awaited here.
  async function confirm() {
    if (!leaving) return;
    try {
      await remove.mutateAsync(leaving.lesson_id);
      setLeaving(null);
      toast.success(copy.lessonRemoved);
    } catch (error) {
      toast.error(copy.removeLessonFailed, {
        description: errorDescription(error),
      });
    }
  }

  return (
    <Fold
      title={t.improve.lessons.title(lessons.data.length)}
      data-testid="improve-lessons"
    >
      <p className="text-muted-foreground border-t px-4 py-3 text-sm">
        {t.improve.lessons.hint}
      </p>
      <ul className="divide-y border-t">
        {[...lessons.data].reverse().map((lesson) => (
          <li
            key={lesson.lesson_id}
            className="flex min-w-0 flex-wrap items-start gap-3 px-4 py-3 text-sm"
          >
            <div className="flex min-w-0 flex-1 basis-64 flex-col gap-1">
              <p className="break-words">{lesson.experience.lesson}</p>
              <p className="text-muted-foreground text-xs break-words">
                {[
                  lesson.experience.cue &&
                    `${copy.lessonCue}: ${lesson.experience.cue}`,
                  `${t.improve.lessons.from}: ${shortTask(lesson.task ?? "")}`,
                ]
                  .filter(Boolean)
                  .join(" · ")}
              </p>
            </div>
            <Button
              variant="outline"
              size="sm"
              onClick={() => setLeaving(lesson)}
            >
              {copy.removeLesson}
            </Button>
          </li>
        ))}
      </ul>
      <ConfirmDialog
        open={leaving !== null}
        onOpenChange={(open) => !open && setLeaving(null)}
        title={copy.removeLessonTitle}
        body={copy.removeLessonBody}
        action={copy.removeLesson}
        pendingAction={copy.removing}
        pending={remove.isPending}
        destructive
        onConfirm={() => void confirm()}
      />
    </Fold>
  );
}
