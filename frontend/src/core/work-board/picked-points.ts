import { useSyncExternalStore } from "react";

import { leftPoints, resultRemarks } from "./board";
import type { WorkItem, WorkLeftPoint, WorkResultPoint } from "./types";

/** The place of a point in its result, or the ID of one that was left. */
type PickedPoint = number | string;

const NONE: readonly PickedPoint[] = [];

/**
 * The points the user picked, by result. The list and the button that sends
 * them are apart, a chat message leaves the DOM when it scrolls away, and the
 * board and the chat show the same item.
 */
const picked = new Map<string, readonly PickedPoint[]>();
const listeners = new Set<() => void>();

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

function setPicked(id: string, picks: readonly PickedPoint[]) {
  if (picks.length > 0) picked.set(id, picks);
  else picked.delete(id);
  for (const listener of listeners) listener();
}

function usePicks(id: string) {
  const read = () => picked.get(id) ?? NONE;
  const picks = useSyncExternalStore(subscribe, read, () => NONE);
  return {
    isPicked: (pick: PickedPoint) => picks.includes(pick),
    toggle: (pick: PickedPoint) =>
      setPicked(
        id,
        read().includes(pick)
          ? read().filter((other) => other !== pick)
          : [...read(), pick],
      ),
    clear: () => setPicked(id, NONE),
  };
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
  const picks = usePicks(remarks?.id ?? "");
  const points = remarks?.points ?? [];
  return {
    ...picks,
    points,
    chosen: points.filter((_, index) => picks.isPicked(index)),
  };
}

const leftId = (itemId: string) => `${itemId} left`;

/** The points that a finished item left, and those picked for a new item. */
export function usePickedLeft(item: Pick<WorkItem, "id" | "left">): {
  points: readonly WorkLeftPoint[];
  chosen: readonly WorkLeftPoint[];
  isPicked: (pointId: string) => boolean;
  toggle: (pointId: string) => void;
  clear: () => void;
} {
  const picks = usePicks(leftId(item.id));
  const points = leftPoints(item);
  return {
    ...picks,
    points,
    // Another item can have taken a picked point meanwhile.
    chosen: points.filter(
      ({ id, given_to }) => given_to === null && picks.isPicked(id),
    ),
  };
}

/** Picks points of an item that was accepted a moment ago. */
export function pickLeft(itemId: string, points: readonly WorkLeftPoint[]) {
  setPicked(
    leftId(itemId),
    points.map(({ id }) => id),
  );
}
