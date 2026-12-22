import type { ModelOutcome, ModelUsage } from "./types";

export function modelUsageRows(models: Record<string, ModelUsage>) {
  return Object.entries(models)
    .map(([name, usage]) => ({ name, ...usage }))
    .sort((a, b) => b.tokens - a.tokens || a.name.localeCompare(b.name));
}

/** The verdict counts of a model as columns that add up to its runs. */
export function outcomeColumns({ runs, verdicts }: ModelOutcome) {
  const count = (verdict: string) => verdicts[verdict] ?? 0;
  const passed = count("success");
  const failed = count("failed");
  const incomplete = count("partial");
  const checked = passed + failed + incomplete;
  return {
    passed,
    failed,
    incomplete,
    checked,
    unchecked: Math.max(0, runs - checked),
  };
}

/** "67% (2/3)": the share with the counts behind it, or null without any. */
export function formatShare(
  part: number,
  whole: number,
  locale: string,
): string | null {
  if (whole <= 0) return null;
  const share = (part / whole).toLocaleString(locale, {
    style: "percent",
    maximumFractionDigits: 0,
  });
  return `${share} (${part.toLocaleString(locale)}/${whole.toLocaleString(locale)})`;
}

/** Day buckets are calendar dates, not UTC instants to shift a second time. */
export function formatUsageDate(date: string, locale: string): string {
  return new Intl.DateTimeFormat(locale, {
    month: "short",
    day: "numeric",
    timeZone: "UTC",
  }).format(new Date(`${date}T12:00:00Z`));
}

export function formatRunDuration(
  seconds: number | null,
  locale: string,
  unknown: string,
): string {
  if (seconds == null || !Number.isFinite(seconds) || seconds < 0)
    return unknown;
  return new Intl.NumberFormat(locale, {
    style: "unit",
    unit: seconds >= 60 ? "minute" : "second",
    unitDisplay: "short",
    maximumFractionDigits: 1,
  }).format(seconds >= 60 ? seconds / 60 : seconds);
}
