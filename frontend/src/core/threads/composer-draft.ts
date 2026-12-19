import { useEffect, useRef } from "react";

const DRAFT_PREFIX = "vassilflow:composer-draft:";
const SAVE_DELAY_MS = 300;

/** Reads or writes per-tab storage; a blocked or full store never breaks typing. */
function withStorage<T>(run: (storage: Storage) => T): T | null {
  try {
    return typeof window === "undefined" ? null : run(window.sessionStorage);
  } catch {
    return null;
  }
}

export function composerDraftKey({
  userId,
  agentName,
  threadId,
}: {
  userId: string;
  agentName: string;
  threadId: string;
}): string {
  return (
    DRAFT_PREFIX +
    [userId, agentName, threadId].map(encodeURIComponent).join(":")
  );
}

export function readComposerDraft(key: string): string {
  return withStorage((storage) => storage.getItem(key)) ?? "";
}

export function writeComposerDraft(key: string, text: string): void {
  withStorage((storage) =>
    text ? storage.setItem(key, text) : storage.removeItem(key),
  );
}

/** Drops every saved draft, so signing out leaves none for the next person. */
export function clearComposerDrafts(): void {
  withStorage((storage) => {
    for (const key of Object.keys(storage)) {
      if (key.startsWith(DRAFT_PREFIX)) storage.removeItem(key);
    }
  });
}

/**
 * Keeps the unsent composer text of each conversation for this browser tab.
 * All new conversations of one agent share a single draft, because their
 * thread id is generated again on every visit.
 */
export function useComposerDraft({
  userId,
  agentName,
  threadId,
  isNewThread,
  text,
  setText,
}: {
  userId: string;
  agentName: string;
  threadId: string;
  isNewThread: boolean;
  text: string;
  setText: (text: string) => void;
}): void {
  const key = composerDraftKey({
    userId,
    agentName,
    threadId: isNewThread ? "new" : threadId,
  });
  const activeRef = useRef<{
    key: string;
    threadId: string;
    text: string;
  } | null>(null);
  // Text just handed to setText; renders before it lands still show old text.
  const restoringRef = useRef<string | null>(null);
  const textRef = useRef(text);
  textRef.current = text;

  useEffect(() => {
    const previous = activeRef.current;
    if (previous?.key === key) {
      previous.threadId = threadId;
      return;
    }
    if (previous?.threadId === threadId) {
      // The same conversation was just created: its draft moves with it.
      // Update it in place: a pending save still holds this object.
      writeComposerDraft(previous.key, "");
      writeComposerDraft(key, previous.text);
      previous.key = key;
      return;
    }
    if (previous) {
      writeComposerDraft(previous.key, previous.text);
    }
    const saved = readComposerDraft(key);
    activeRef.current = { key, threadId, text: saved };
    if (saved !== textRef.current) {
      restoringRef.current = saved;
      setText(saved);
    }
  }, [key, setText, threadId]);

  useEffect(() => {
    const active = activeRef.current;
    if (!active) {
      return;
    }
    if (restoringRef.current !== null) {
      if (restoringRef.current !== text) {
        return;
      }
      restoringRef.current = null;
    }
    active.text = text;
    if (!text) {
      writeComposerDraft(active.key, "");
      return;
    }
    const timer = setTimeout(
      () => writeComposerDraft(active.key, active.text),
      SAVE_DELAY_MS,
    );
    return () => clearTimeout(timer);
  }, [text]);

  useEffect(() => {
    const flush = () => {
      const active = activeRef.current;
      if (active) writeComposerDraft(active.key, active.text);
    };
    window.addEventListener("pagehide", flush);
    return () => {
      window.removeEventListener("pagehide", flush);
      flush();
    };
  }, []);
}
