export interface DiffRow {
  text: string;
  /** Line in the new file, or in the old one for a deleted line; null for headers. */
  line: number | null;
}

/** Give each line of a unified diff the number that a person would name it by. */
export function numberDiffLines(diff: string): DiffRow[] {
  let before = 0;
  let after = 0;
  let inHunk = false;
  return diff.split("\n").map((text) => {
    const hunk = /^@@ -(\d+)(?:,\d+)? \+(\d+)/.exec(text);
    if (hunk) {
      before = Number(hunk[1]);
      after = Number(hunk[2]);
      inHunk = true;
      return { text, line: null };
    }
    if (!inHunk || text.startsWith("\\")) return { text, line: null };
    if (text.startsWith("+")) return { text, line: after++ };
    if (text.startsWith("-")) return { text, line: before++ };
    before++;
    return { text, line: after++ };
  });
}
