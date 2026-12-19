export const MAX_PREVIEW_ROWS = 200;
export const MAX_PREVIEW_COLUMNS = 50;
const MAX_PREVIEW_CHARACTERS = 1_048_576;

export type DelimitedPreview = {
  /** Non-empty records, at most one header plus `MAX_PREVIEW_ROWS`. */
  rows: string[][];
  /** Widest record read, which may exceed `MAX_PREVIEW_COLUMNS`. */
  columnCount: number;
  /** Whether the file continues past the rows returned. */
  limited: boolean;
};

/** Excel writes `.csv` with semicolons where the comma is a decimal mark. */
function detectCsvDelimiter(content: string): string {
  const newline = content.search(/[\r\n]/);
  const header = (newline < 0 ? content : content.slice(0, newline)).replace(
    /"[^"]*"/g,
    "",
  );
  return header.split(";").length > header.split(",").length ? ";" : ",";
}

/** Reads the first rows of a CSV or TSV file, including quoted fields. */
export function parseDelimitedPreview(
  source: string,
  language: "csv" | "tsv",
): DelimitedPreview {
  const content = source.replace(/^\uFEFF/, "");
  const delimiter = language === "tsv" ? "\t" : detectCsvDelimiter(content);
  const end = Math.min(content.length, MAX_PREVIEW_CHARACTERS);
  const rows: string[][] = [];
  let columnCount = 0;
  let row: string[] = [];
  let field = "";
  let quoted = false;
  let index = 0;

  const endRow = () => {
    row.push(field);
    field = "";
    if (row.length > 1 || row[0] !== "") {
      columnCount = Math.max(columnCount, row.length);
      rows.push(row.slice(0, MAX_PREVIEW_COLUMNS));
    }
    row = [];
  };

  for (; index < end && rows.length <= MAX_PREVIEW_ROWS; index += 1) {
    const char = content[index]!;
    if (quoted) {
      if (char !== '"') {
        field += char;
      } else if (content[index + 1] === '"') {
        field += char;
        index += 1;
      } else {
        quoted = false;
      }
    } else if (char === '"' && field === "") {
      quoted = true;
    } else if (char === delimiter) {
      row.push(field);
      field = "";
    } else if (char === "\n" || char === "\r") {
      if (char === "\r" && content[index + 1] === "\n") {
        index += 1;
      }
      endRow();
    } else {
      field += char;
    }
  }

  const limited = index < content.length;
  if (!limited) {
    endRow();
  }
  return { rows, columnCount, limited };
}
