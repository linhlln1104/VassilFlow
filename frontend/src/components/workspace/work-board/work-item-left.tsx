"use client";

import Link from "next/link";

import { useI18n } from "@/core/i18n/hooks";
import { groupLeft, pathOfWorkItem } from "@/core/work-board/board";
import { usePickedLeft } from "@/core/work-board/picked-points";
import type { WorkItem, WorkLeftPoint } from "@/core/work-board/types";

import { PickablePoint, WorkPointText } from "./work-item-reason";

/**
 * What a finished item leaves undone, and the items that go on with it. The
 * picked points go into a new item with a button of `WorkItemActions`.
 */
export function WorkItemLeft({ item }: { item: WorkItem }) {
  const { t } = useI18n();
  const f = t.workBoard.follow;
  const { points, isPicked, toggle } = usePickedLeft(item);
  const followers = item.followed_by ?? [];
  if (points.length === 0 && followers.length === 0) return null;

  const statusOf = (status: string | null | undefined) =>
    status && Object.hasOwn(t.workBoard.columns, status)
      ? t.workBoard.columns[status as keyof typeof t.workBoard.columns]
      : "";
  const { open, before, rare, extra, small } = groupLeft(points);
  const groups: [title: string, points: WorkLeftPoint[]][] = [
    [f.open(open.length), open],
    [f.rare(rare.length), rare],
    [f.before(before.length), before],
    [f.extra(extra.length), extra],
    [f.small(small.length), small],
  ];

  const text = (point: WorkLeftPoint) => (
    <span className="min-w-0 flex-1">
      <WorkPointText
        point={point}
        withKind={point.kind !== "note" && point.kind !== "extra"}
      />
      {point.key && point.key !== item.key && (
        <span className="text-muted-foreground block font-mono text-xs">
          {point.key}
        </span>
      )}
    </span>
  );
  const row = (point: WorkLeftPoint) => {
    if (point.given_to === null) {
      return (
        <PickablePoint
          key={point.id}
          point={point}
          partKey={point.key !== item.key ? point.key : undefined}
          checked={isPicked(point.id)}
          onToggle={() => toggle(point.id)}
        />
      );
    }
    const taker = followers.find(({ id }) => id === point.given_to);
    return (
      <div key={point.id} className="flex min-w-0 flex-col items-start gap-1">
        {text(point)}
        <Link
          href={pathOfWorkItem(point.given_to)}
          className="text-xs font-medium underline-offset-2 hover:underline"
        >
          {f.given(taker?.key ?? "", statusOf(taker?.status))}
        </Link>
      </div>
    );
  };

  return (
    <section
      aria-label={f.left}
      data-testid="work-item-left"
      className="flex min-w-0 flex-col gap-3 text-sm"
    >
      {points.length > 0 && (
        <div className="flex flex-col gap-1">
          <h3 className="font-medium">{f.left}</h3>
          {points.some(({ given_to }) => given_to === null) && (
            <p className="text-muted-foreground text-xs">{f.pickHint}</p>
          )}
        </div>
      )}
      {groups.map(
        ([title, group]) =>
          group.length > 0 && (
            <fieldset key={title} className="flex min-w-0 flex-col gap-2">
              <legend className="mb-1 text-xs font-medium">{title}</legend>
              {group.map(row)}
            </fieldset>
          ),
      )}
      {followers.length > 0 && (
        <div className="flex min-w-0 flex-col gap-1">
          <h3 className="font-medium">{f.followers}</h3>
          <ul className="flex min-w-0 flex-col gap-1">
            {followers.map(({ id, key, title, status }) => (
              <li key={id} className="min-w-0 break-words">
                <Link
                  href={pathOfWorkItem(id)}
                  className="underline-offset-2 hover:underline"
                >
                  <span className="font-mono text-xs">{key}</span> {title}
                </Link>{" "}
                <span className="text-muted-foreground text-xs">
                  {statusOf(status)}
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
