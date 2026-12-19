import { describe, expect, test } from "@rstest/core";

import {
  MAX_PREVIEW_COLUMNS,
  MAX_PREVIEW_ROWS,
  parseDelimitedPreview,
} from "@/core/artifacts/delimited-preview";

describe("parseDelimitedPreview", () => {
  test("reads quoted delimiters, escaped quotes and line breaks", () => {
    expect(
      parseDelimitedPreview(
        '\uFEFFname,note\r\n"Lan, Anh","says ""hi""\nthere"\r\n',
        "csv",
      ),
    ).toEqual({
      rows: [
        ["name", "note"],
        ["Lan, Anh", 'says "hi"\nthere'],
      ],
      columnCount: 2,
      limited: false,
    });
  });

  test("detects the semicolons Excel writes in comma-decimal locales", () => {
    expect(
      parseDelimitedPreview('"tên, họ";giá\nCà phê;2,5', "csv").rows,
    ).toEqual([
      ["tên, họ", "giá"],
      ["Cà phê", "2,5"],
    ]);
  });

  test("keeps commas in tab-separated files and skips blank lines", () => {
    expect(parseDelimitedPreview("a,b\tc\n\n1\t\n", "tsv").rows).toEqual([
      ["a,b", "c"],
      ["1", ""],
    ]);
  });

  test("bounds rows and columns and says when the file continues", () => {
    const line = Array.from({ length: 60 }, (_, index) => index).join(",");
    const exact = Array(MAX_PREVIEW_ROWS + 1)
      .fill(line)
      .join("\n");

    const whole = parseDelimitedPreview(exact, "csv");
    expect(whole.rows).toHaveLength(MAX_PREVIEW_ROWS + 1);
    expect(whole.rows[0]).toHaveLength(MAX_PREVIEW_COLUMNS);
    expect(whole).toMatchObject({ columnCount: 60, limited: false });
    expect(parseDelimitedPreview(`${exact}\n`, "csv").limited).toBe(false);

    const longer = parseDelimitedPreview(`${exact}\n${line}`, "csv");
    expect(longer.rows).toHaveLength(MAX_PREVIEW_ROWS + 1);
    expect(longer.limited).toBe(true);
  });

  test("returns no rows for an empty file", () => {
    expect(parseDelimitedPreview("\n", "csv").rows).toEqual([]);
  });

  test("drops the unfinished record of a file past the size bound", () => {
    const preview = parseDelimitedPreview(
      `a,b\n1,"${"x".repeat(1_100_000)}"`,
      "csv",
    );
    expect(preview).toMatchObject({ rows: [["a", "b"]], limited: true });
  });
});
