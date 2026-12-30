"""The kind of work a request is, and what a practitioner of it checks.

The host decides the kind from the request and the names of its files; no model
takes part. The text is general craft. It never says anything about one task's
answer or about how a result may be graded.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable
from pathlib import PurePosixPath
from typing import Final

CODING: Final = "coding"
INTERFACE: Final = "interface"
TABLES: Final = "tables"
RECONCILIATION: Final = "reconciliation"
DOCUMENTS: Final = "documents"
GENERAL: Final = "general"

_SUFFIXES = {
    CODING: {".py", ".ts", ".js", ".go", ".rs", ".java", ".cs", ".c", ".cpp", ".h", ".rb", ".php", ".sql", ".sh", ".kt", ".swift", ".toml", ".yaml", ".yml"},
    INTERFACE: {".html", ".css", ".scss", ".tsx", ".jsx", ".vue", ".svelte"},
    TABLES: {".csv", ".tsv", ".xlsx", ".xls", ".xlsm", ".parquet"},
    DOCUMENTS: {".md", ".docx", ".pdf", ".pptx", ".txt", ".rtf", ".odt"},
}
_WORDS = {
    CODING: r"function|bug|unit tests?|pytest|refactor|class|module|api|endpoint|migration|hàm|sửa lỗi|lập trình|mã nguồn",
    INTERFACE: r"web ?page|user interface|\bui\b|component|layout|responsive|button|giao diện|trang web|nút",
    TABLES: r"table|spreadsheet|columns?|rows?|csv|totals?|calculate|bảng|cột|dòng|tính",
    RECONCILIATION: r"reconcil\w*|audit|match(?:es|ing)?|mismatch\w*|discrepanc\w*|cross-check|đối chiếu|đối soát|kiểm toán|so khớp|sai lệch",
    DOCUMENTS: r"report|memo|letter|proofread|draft|summary|essay|contract|báo cáo|văn bản|tóm tắt|soát lỗi|thư",
}


def task_type(task: str, paths: Iterable[str] = ()) -> str:
    """The most likely kind; ``general`` when nothing points to one."""
    votes: Counter[str] = Counter()
    suffixes = Counter(PurePosixPath(path).suffix.lower() for path in paths)
    for kind, known in _SUFFIXES.items():
        votes[kind] += 2 * min(3, sum(count for suffix, count in suffixes.items() if suffix in known))
    for kind, words in _WORDS.items():
        votes[kind] += min(4, len(re.findall(rf"\b(?:{words})\b", task, re.IGNORECASE)))
    if votes[RECONCILIATION] and votes[TABLES]:
        votes[RECONCILIATION] += votes[TABLES]
    kind, count = max(votes.items(), key=lambda item: (item[1], item[0]))
    return kind if count >= 2 else GENERAL


_LENS = {
    CODING: """\
- The tests and the callers of the code define what must keep working; read them before the edit.
- A check counts only when it ran AFTER the last write. A test that passed earlier proves nothing about the final files.
- Look for the cases a quick change misses: empty input, limits, failure of a dependency, the second caller.
- Report what was not tested. Never weaken a test to make it pass.""",
    INTERFACE: """\
- Every control does what its label says, and every state is shown: loading, empty, error, success.
- Each script, style and route that a page refers to exists. Open the final files again after the last write to confirm it.
- The page works with a keyboard and on a narrow screen, and follows the look of the pages around it.""",
    TABLES: """\
- Settle the units, the rounding step, the order of operations and the sort order from the request before the first figure.
- Compute each figure from the source rows, not from another figure that was already rounded.
- After the last write, read the file back: count its rows against the source, recompute the totals, and look for blanks, repeated keys and columns that were not asked for.""",
    RECONCILIATION: """\
- State the join key first, with its exact normalisation: spaces, case, leading zeros, date formats.
- Sort every record into matched, only here, only there, or in conflict. The four counts must add up to the source counts.
- A finding names its record, both values and the rule it breaks. A record that breaks no stated rule is no finding, and a rule with an exception is applied with the exception.
- After the last write, go through the rules once more, one by one, and confirm which records each of them gives.""",
    DOCUMENTS: """\
- The reader and the decision they have to make fix the structure and the length.
- Every fact, name, date and figure traces to the source. What the source does not say is marked as open, not filled in.
- When a text is corrected, everything that is right stays word for word.
- After the last write, compare the document with the request section by section.""",
    GENERAL: """\
- List what the request asks for as separate items and confirm each one in the final result.
- Every claim traces to the material; what it does not settle is said openly.""",
}


def lens(kind: str) -> str:
    return f"# WHAT THIS KIND OF WORK NEEDS\n\nThe host takes this request for {kind} work. Judge that yourself; the request decides.\n\n{_LENS[kind]}"
