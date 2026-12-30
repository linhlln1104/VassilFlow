"use client";

import type {
  CostRole,
  CostSum,
  ExperimentRecord,
} from "@/core/harness-search/types";
import { useI18n } from "@/core/i18n/hooks";
import { formatTokens } from "@/core/work-board/board";

import { Fold } from "./fold";

const ROLES: CostRole[] = [
  "executor",
  "inv",
  "dom",
  "compose",
  "select",
  "reflect",
];

/** What the work spent so far, by role, with everything that makes the numbers uncertain. */
export function CostCard({ record }: { record: ExperimentRecord }) {
  const { t, locale } = useI18n();
  const copy = t.improve.cost;
  const cost = record.result?.cost;
  if (!cost || cost.total.runs === 0) return null;
  const tokens = (sum: CostSum) =>
    sum.total_tokens > 0
      ? formatTokens(sum.total_tokens, locale)
      : t.improve.run.unknown;
  const warnings = [
    !cost.complete && copy.incomplete,
    cost.total.failed_calls > 0 && copy.failedCalls(cost.total.failed_calls),
  ].filter((text): text is string => Boolean(text));
  // Most often every run differs from the request in the same way.
  const labelsByReason = new Map<string, Set<string>>();
  for (const { label, reason } of cost.fallbacks) {
    labelsByReason.set(
      reason,
      (labelsByReason.get(reason) ?? new Set()).add(label),
    );
  }
  return (
    <Fold title={copy.title} data-testid="improve-spent">
      <div className="flex min-w-0 flex-col gap-3 border-t p-4 text-sm">
        <p>{copy.summary(tokens(cost.total), tokens(cost.to_result))}</p>
        <div className="overflow-x-auto">
          <table className="w-full text-left tabular-nums">
            <thead className="text-muted-foreground text-xs">
              <tr>
                <th scope="col" className="py-1 pr-4 font-normal">
                  {copy.role}
                </th>
                <th scope="col" className="py-1 pr-4 text-right font-normal">
                  {copy.runs}
                </th>
                <th scope="col" className="py-1 pr-4 text-right font-normal">
                  {copy.calls}
                </th>
                <th scope="col" className="py-1 text-right font-normal">
                  {t.improve.run.tokens}
                </th>
              </tr>
            </thead>
            <tbody>
              {ROLES.map((role) => {
                const sum = cost.roles[role];
                return (
                  sum && (
                    <tr key={role} className="border-t">
                      <th scope="row" className="py-1.5 pr-4 font-normal">
                        {copy.roles[role]}
                      </th>
                      <td className="py-1.5 pr-4 text-right">{sum.runs}</td>
                      <td className="py-1.5 pr-4 text-right">{sum.calls}</td>
                      <td className="py-1.5 text-right">{tokens(sum)}</td>
                    </tr>
                  )
                );
              })}
            </tbody>
          </table>
        </div>
        {(warnings.length > 0 || cost.fallbacks.length > 0) && (
          <ul className="list-disc space-y-1 pl-5 break-words text-amber-700 dark:text-amber-400">
            {warnings.map((text) => (
              <li key={text}>{text}</li>
            ))}
            {[...labelsByReason].map(([reason, labels]) => (
              <li key={reason}>
                {copy.fallback([...labels].join(", "))} {reason}
              </li>
            ))}
          </ul>
        )}
      </div>
    </Fold>
  );
}
