"use client";

import { useEffect, useState } from "react";

import { useI18n } from "@/core/i18n/hooks";
import {
  formatRunDuration,
  parseRunStartTime,
} from "@/core/messages/run-duration";

/** Time since `since`. It ticks by itself, so its parents do not have to. */
export function Elapsed({ since }: { since: string | null | undefined }) {
  const { t } = useI18n();
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);
  const start = parseRunStartTime(since);
  if (start === null) return null;
  const duration = formatRunDuration(
    Math.max(0, Math.floor((now - start) / 1000)),
    t.runDuration,
  );
  return duration && t.improve.elapsed(duration);
}
