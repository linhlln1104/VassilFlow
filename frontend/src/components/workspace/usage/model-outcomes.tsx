import type { Translations } from "@/core/i18n/locales/types";
import { formatShare, outcomeColumns } from "@/core/usage/format";
import type { ModelOutcome } from "@/core/usage/types";

const cell = "px-4 py-3 text-right whitespace-nowrap tabular-nums";

export function ModelOutcomes({
  outcomes,
  locale,
  text,
}: {
  outcomes: ModelOutcome[];
  locale: string;
  text: Translations["usage"];
}) {
  if (outcomes.length === 0)
    return (
      <p className="text-muted-foreground py-4 text-sm">{text.noOutcomes}</p>
    );
  const count = (value: number) => value.toLocaleString(locale);
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm" aria-label={text.outcomes}>
        <thead>
          <tr className="text-muted-foreground border-b">
            <th scope="col" className="px-4 py-3 text-left">
              {text.model}
            </th>
            {[
              text.passRate,
              text.passed,
              text.failed,
              text.incomplete,
              text.unchecked,
              text.runs,
              text.approvalRate,
            ].map((label) => (
              <th key={label} scope="col" className={cell}>
                {label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {outcomes.map((outcome) => {
            const columns = outcomeColumns(outcome);
            return (
              <tr key={outcome.model ?? ""} className="border-b last:border-0">
                <th
                  scope="row"
                  className="max-w-60 px-4 py-3 text-left font-medium break-words"
                >
                  {outcome.model ?? text.unknown}
                </th>
                <td className={cell}>
                  {formatShare(columns.passed, columns.checked, locale) ?? "—"}
                </td>
                <td className={cell}>{count(columns.passed)}</td>
                <td className={cell}>{count(columns.failed)}</td>
                <td className={cell}>{count(columns.incomplete)}</td>
                <td className={cell}>{count(columns.unchecked)}</td>
                <td className={cell}>{count(outcome.runs)}</td>
                <td className={cell}>
                  {formatShare(outcome.approved, outcome.reviews, locale) ??
                    "—"}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
