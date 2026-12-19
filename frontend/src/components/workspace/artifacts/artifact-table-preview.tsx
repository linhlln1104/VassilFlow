import { useMemo, useState } from "react";

import {
  MAX_PREVIEW_COLUMNS,
  parseDelimitedPreview,
} from "@/core/artifacts/delimited-preview";
import { useI18n } from "@/core/i18n/hooks";

/** Shows the first rows of a CSV or TSV file as a table. */
export function ArtifactTablePreview({
  content,
  language,
}: {
  content: string;
  language: "csv" | "tsv";
}) {
  const { t } = useI18n();
  const [hasHeader, setHasHeader] = useState(true);
  const { rows, columnCount, limited } = useMemo(
    () => parseDelimitedPreview(content, language),
    [content, language],
  );
  const header = hasHeader ? rows[0] : undefined;
  const body = hasHeader ? rows.slice(1) : rows;
  const columns = Array.from(
    { length: Math.min(columnCount, MAX_PREVIEW_COLUMNS) },
    (_, index) => index,
  );

  if (rows.length === 0) {
    return (
      <p className="text-muted-foreground p-6 text-sm">
        {t.artifactTable.empty}
      </p>
    );
  }

  return (
    <div
      className="flex size-full min-h-0 flex-col"
      data-testid="artifact-table-preview"
    >
      <div className="text-muted-foreground flex shrink-0 flex-wrap items-center justify-between gap-3 border-b px-4 py-2 text-xs">
        <span>
          {limited
            ? t.artifactTable.firstRows(body.length)
            : t.artifactTable.rows(body.length)}
          {columnCount > MAX_PREVIEW_COLUMNS &&
            ` · ${t.artifactTable.firstColumns(MAX_PREVIEW_COLUMNS)}`}
        </span>
        <label className="flex cursor-pointer items-center gap-2">
          <input
            type="checkbox"
            checked={hasHeader}
            onChange={(event) => setHasHeader(event.target.checked)}
            className="accent-primary size-3.5"
          />
          {t.artifactTable.header}
        </label>
      </div>
      <div className="min-h-0 flex-1 overflow-auto">
        <table className="min-w-full border-separate border-spacing-0 text-sm">
          <thead className="bg-muted sticky top-0">
            <tr>
              <th className="text-muted-foreground border-b px-3 py-2 text-right text-xs font-normal">
                #
              </th>
              {columns.map((column) => (
                <th
                  key={column}
                  scope="col"
                  className="max-w-80 truncate border-b border-l px-3 py-2 text-left text-xs font-medium"
                >
                  {header ? header[column] : t.artifactTable.column(column + 1)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {body.map((row, index) => (
              <tr key={index} className="even:bg-muted/20">
                <td className="text-muted-foreground border-b px-3 py-2 text-right align-top text-xs tabular-nums">
                  {index + 1}
                </td>
                {columns.map((column) => (
                  <td
                    key={column}
                    className="border-b border-l px-3 py-2 align-top"
                  >
                    <div
                      className="line-clamp-3 max-w-80 break-words whitespace-pre-wrap"
                      title={row[column]}
                    >
                      {row[column]}
                    </div>
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
