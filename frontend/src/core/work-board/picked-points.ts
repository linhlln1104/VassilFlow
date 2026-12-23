import { useSyncExternalStore } from "react";

import { resultRemarks } from "./board";
import type { WorkItem, WorkResultPoint } from "./types";

const NONE: readonly number[] = [];

/**
 * The points the user picked, by result. The list and the button that sends
 * them are apart, a chat message leaves the DOM when it scrolls away, and the
 * board and the chat show the same item.
 */
const picked = new Map<string, readonly number[]>();
const listeners = new Set<() => void>();

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

function setPicked(id: string, indexes: readonly number[]) {
  if (indexes.length > 0) picked.set(id, indexes);
  else picked.delete(id);
  for (const listener of listeners) listener();
}

/** The points of a result that waits for the user, and those picked to fix. */
export function usePickedPoints(
  item: Pick<WorkItem, "id" | "status" | "waiting_on" | "history">,
): {
  points: readonly WorkResultPoint[];
  chosen: readonly WorkResultPoint[];
  isPicked: (index: number) => boolean;
  toggle: (index: number) => void;
  clear: () => void;
} {
  const remarks = resultRemarks(item);
  const id = remarks?.id ?? "";
  const points = remarks?.points ?? [];
  const read = () => picked.get(id) ?? NONE;
  const indexes = useSyncExternalStore(subscribe, read, () => NONE);
  return {
    points,
    chosen: points.filter((_, index) => indexes.includes(index)),
    isPicked: (index) => indexes.includes(index),
    toggle: (index) =>
      setPicked(
        id,
        read().includes(index)
          ? read().filter((other) => other !== index)
          : [...read(), index],
      ),
    clear: () => setPicked(id, NONE),
  };
}
