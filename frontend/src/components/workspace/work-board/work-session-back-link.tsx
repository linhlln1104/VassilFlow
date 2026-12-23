"use client";

import { ArrowLeftIcon } from "lucide-react";
import Link from "next/link";

import { useI18n } from "@/core/i18n/hooks";
import { pathOfWorkItem } from "@/core/work-board/board";

/** Thread metadata the board writes on its agents' sessions. */
const WORK_ITEM_METADATA_KEY = "work_board_item";

/** The way back from an agent's session to its item; nothing in other chats. */
export function WorkSessionBackLink({
  metadata,
}: {
  metadata?: Record<string, unknown> | null;
}) {
  const { t } = useI18n();
  const itemId = metadata?.[WORK_ITEM_METADATA_KEY];
  if (typeof itemId !== "string" || !itemId) return null;
  const label = t.workBoard.session.back;
  return (
    <Link
      href={pathOfWorkItem(itemId)}
      title={label}
      aria-label={label}
      className="hover:bg-muted flex shrink-0 items-center gap-1 rounded-full border px-2 py-1 text-xs"
    >
      <ArrowLeftIcon aria-hidden className="size-3" />
      <span className="hidden sm:inline">{label}</span>
    </Link>
  );
}
