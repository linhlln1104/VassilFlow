"use client";

import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import {
  Command,
  CommandInput,
  CommandItem,
  CommandList,
} from "@/components/ui/command";
import { useI18n } from "@/core/i18n/hooks";
import { useInfiniteThreads } from "@/core/threads/hooks";
import type { AgentThread } from "@/core/threads/types";
import { agentNameOfThread, titleOfThread } from "@/core/threads/utils";

const SEARCH_DELAY_MS = 250;

/** Finds a conversation by its title, old ones too. */
export function ChatPicker({
  labelId,
  value,
  onChange,
}: {
  labelId: string;
  value: AgentThread | null;
  onChange: (thread: AgentThread | null) => void;
}) {
  const { t } = useI18n();
  const s = t.improve.start;
  const [words, setWords] = useState("");
  const [asked, setAsked] = useState("");
  useEffect(() => {
    const timer = setTimeout(() => setAsked(words.trim()), SEARCH_DELAY_MS);
    return () => clearTimeout(timer);
  }, [words]);
  const query = useInfiniteThreads(
    { archived: false, ...(asked && { query: asked }) },
    { enabled: value === null },
  );
  const threads = (query.data?.pages ?? []).flat();

  if (value) {
    return (
      <div className="flex min-w-0 items-center gap-2 rounded-md border py-1 pr-1 pl-3">
        <span className="min-w-0 flex-1 truncate text-sm">
          {titleOfThread(value, t.pages.untitled)}
        </span>
        <Button
          type="button"
          variant="ghost"
          size="sm"
          onClick={() => onChange(null)}
        >
          {s.chatChange}
        </Button>
      </div>
    );
  }
  return (
    // The server searches, so nothing is filtered here.
    <Command
      shouldFilter={false}
      className="h-auto rounded-md border"
      aria-labelledby={labelId}
    >
      <CommandInput
        value={words}
        onValueChange={setWords}
        placeholder={s.chatSearch}
        aria-label={s.chatSearch}
      />
      <CommandList className="max-h-44 p-1">
        {threads.map((thread) => {
          // The runs use the default agent, so another agent's chat does not fit.
          const other = Boolean(agentNameOfThread(thread));
          return (
            <CommandItem
              key={thread.thread_id}
              value={thread.thread_id}
              disabled={other}
              onSelect={() => onChange(thread)}
              className="flex-col items-start gap-0"
            >
              <span className="w-full truncate">
                {titleOfThread(thread, t.pages.untitled)}
              </span>
              {other && <span className="text-xs">{s.chatOtherAgent}</span>}
            </CommandItem>
          );
        })}
        {threads.length === 0 && (
          <p className="text-muted-foreground p-3 text-sm" role="status">
            {query.isPending
              ? t.common.loading
              : query.isError
                ? s.chatsFailed
                : asked
                  ? s.chatNoMatch
                  : s.noChats}
          </p>
        )}
      </CommandList>
    </Command>
  );
}
