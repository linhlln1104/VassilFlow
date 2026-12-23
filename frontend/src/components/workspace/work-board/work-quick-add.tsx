"use client";

import { Loader2Icon, PlayIcon } from "lucide-react";
import { useId, useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";
import { useI18n } from "@/core/i18n/hooks";
import { useLocalSettings } from "@/core/settings/hooks";
import { useInfiniteThreads } from "@/core/threads/hooks";
import { projectIdOfThread, titleOfThread } from "@/core/threads/utils";
import {
  decodeAssignee,
  DEFAULT_AGENT,
  draftOfWork,
  encodeAssignee,
  NONE_VALUE,
} from "@/core/work-board/board";
import { useAssignWork, WorkNotStartedError } from "@/core/work-board/hooks";
import type { WorkItem } from "@/core/work-board/types";
import { isIMEComposing } from "@/lib/ime";

import type { WorkLookups } from "./use-work-lookups";
import { errorDescription } from "./work-item-state";
import { AssigneeSelect, Field, ModelSelect } from "./work-pickers";

const DEFAULT_ASSIGNEE = encodeAssignee("agent", DEFAULT_AGENT);

/**
 * One sentence that becomes a running item. The user's own words are the
 * approval, so there is no second click; the result still waits for them. The
 * choices appear with the text, and the defaults fit most work.
 */
export function WorkQuickAdd({
  projectId,
  lookups,
  onOpen,
}: {
  projectId: string | null;
  lookups: WorkLookups;
  onOpen: (item: WorkItem) => void;
}) {
  const { t } = useI18n();
  const q = t.workBoard.quick;
  const d = t.workBoard.dialog;
  const id = useId();
  const assign = useAssignWork();
  const [settings, setSettings] = useLocalSettings();
  const [text, setText] = useState("");
  const [assignee, setAssignee] = useState(DEFAULT_ASSIGNEE);
  const [chatId, setChatId] = useState(NONE_VALUE);
  const writing = text.trim() !== "";
  const chats = useInfiniteThreads({ archived: false }, { enabled: writing });
  const threads = (chats.data?.pages ?? [])
    .flat()
    .filter((thread) => !projectId || projectIdOfThread(thread) === projectId);
  const chat = threads.find((thread) => thread.thread_id === chatId);
  // Without a choice made here, work runs on the model the user chats with.
  const wanted =
    settings.workModel === undefined
      ? settings.context.model_name
      : settings.workModel;
  const model =
    wanted && lookups.models.some(({ name }) => name === wanted)
      ? wanted
      : null;

  const submit = () => {
    if (!writing || assign.isPending) return;
    const choice = decodeAssignee(assignee, "");
    assign.mutate(
      {
        ...draftOfWork(text),
        project_id: chat ? projectIdOfThread(chat) : projectId,
        status: "todo",
        priority: "medium",
        assignee_kind: choice.kind,
        assignee: choice.assignee,
        // A team brings its own reviewer.
        reviewer_agent: choice.kind === "team" ? null : DEFAULT_AGENT,
        model_name: model,
        acceptance: true,
        source_thread_id: chat?.thread_id ?? null,
      },
      {
        onSuccess: (item) => {
          setText("");
          toast.success(q.assigned(item.key), {
            action: { label: q.open, onClick: () => onOpen(item) },
          });
        },
        onError: (error) => {
          if (error instanceof WorkNotStartedError) {
            // The item is on the board; sending the text again would copy it.
            setText("");
            toast.error(q.notStarted(error.item.key), {
              description: errorDescription(error),
              action: { label: q.open, onClick: () => onOpen(error.item) },
            });
            return;
          }
          toast.error(q.failed, { description: errorDescription(error) });
        },
      },
    );
  };

  return (
    <form
      data-testid="work-quick-add"
      onSubmit={(event) => {
        event.preventDefault();
        submit();
      }}
      className="flex flex-col gap-3"
    >
      <div className="flex items-start gap-2">
        <Textarea
          value={text}
          rows={1}
          maxLength={20000}
          aria-label={q.label}
          placeholder={q.placeholder}
          className="max-h-40 min-h-9 flex-1 resize-none py-1.5"
          onChange={(event) => setText(event.target.value)}
          onKeyDown={(event) => {
            if (
              event.key !== "Enter" ||
              event.shiftKey ||
              isIMEComposing(event)
            ) {
              return;
            }
            event.preventDefault();
            submit();
          }}
        />
        <Button type="submit" disabled={!writing || assign.isPending}>
          {assign.isPending ? (
            <Loader2Icon aria-hidden className="motion-safe:animate-spin" />
          ) : (
            <PlayIcon aria-hidden />
          )}
          {assign.isPending ? q.assigning : q.assign}
        </Button>
      </div>
      {writing && (
        <div className="flex flex-col gap-2">
          <div className="grid gap-3 sm:grid-cols-3">
            <Field id={`${id}-assignee`} label={d.assignee}>
              <AssigneeSelect
                id={`${id}-assignee`}
                value={assignee}
                onChange={setAssignee}
                agents={lookups.agents}
                teams={lookups.teams}
                runnableOnly
              />
            </Field>
            <Field id={`${id}-chat`} label={q.files}>
              <Select
                value={chat ? chat.thread_id : NONE_VALUE}
                onValueChange={setChatId}
              >
                <SelectTrigger
                  id={`${id}-chat`}
                  className="w-full min-w-0 *:data-[slot=select-value]:truncate"
                >
                  <SelectValue />
                </SelectTrigger>
                <SelectContent className="max-w-[calc(100vw-2rem)]">
                  <SelectItem value={NONE_VALUE}>{q.noFiles}</SelectItem>
                  {threads.map((thread) => (
                    <SelectItem key={thread.thread_id} value={thread.thread_id}>
                      <span className="truncate">
                        {titleOfThread(thread, t.pages.untitled)}
                      </span>
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </Field>
            <Field id={`${id}-model`} label={d.model}>
              <ModelSelect
                id={`${id}-model`}
                value={model}
                onChange={(value) => setSettings("workModel", value)}
                models={lookups.models}
                defaultLabel={d.modelDefault}
              />
            </Field>
          </div>
          <p className="text-muted-foreground text-xs">
            {chat ? q.hintChat : q.hint}
          </p>
        </div>
      )}
    </form>
  );
}
