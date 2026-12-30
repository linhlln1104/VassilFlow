import type { Message } from "@langchain/langgraph-sdk";
import { expect, test } from "@rstest/core";

import { buildWriteFileArtifactURL } from "@/core/artifacts/utils";
import { numberDiffLines } from "@/core/workbench/diff";
import { buildFileTree, filterFiles } from "@/core/workbench/files";
import {
  collectStepTurns,
  filesTouchedNow,
  filterStepTurns,
  groupByRequest,
} from "@/core/workbench/steps";
import {
  fileTab,
  neighbourOf,
  upsertTab,
  type WorkbenchTab,
} from "@/core/workbench/tabs";

const FOLDER = "/mnt/user-data/workspace";
const changes: WorkbenchTab = { id: "changes", kind: "changes" };

test("every write to a file shares the file's tab", () => {
  const write = buildWriteFileArtifactURL({
    filepath: `${FOLDER}/app.py`,
    messageId: "m1",
    toolCallId: "c1",
  });
  expect(fileTab(write).id).toBe(fileTab(`${FOLDER}/app.py`).id);
});

test("the agent's files take over one tab, and a file the user opened stays", () => {
  let tabs = upsertTab([changes], fileTab(`${FOLDER}/a.py`, true));
  tabs = upsertTab(tabs, fileTab(`${FOLDER}/b.py`, true));
  expect(tabs.map((tab) => tab.id)).toEqual(["changes", `file:${FOLDER}/b.py`]);

  tabs = upsertTab(tabs, fileTab(`${FOLDER}/b.py`));
  tabs = upsertTab(tabs, fileTab(`${FOLDER}/b.py`, true));
  tabs = upsertTab(tabs, fileTab(`${FOLDER}/c.py`, true));
  expect(tabs.map((tab) => [tab.id, Boolean(tab.preview)])).toEqual([
    ["changes", false],
    [`file:${FOLDER}/b.py`, false],
    [`file:${FOLDER}/c.py`, true],
  ]);
});

test("showing a tab again keeps what it holds unless that is named", () => {
  const tabs = upsertTab([{ ...changes, runId: "run-1" }], changes);
  expect(tabs).toEqual([{ ...changes, runId: "run-1" }]);
  expect(upsertTab(tabs, { ...changes, runId: null })[0]?.runId).toBeNull();
});

test("a closed tab hands over to its right neighbour, else to its left one", () => {
  const tabs = [changes, fileTab("/a"), fileTab("/b")];
  expect(neighbourOf(tabs, "file:/a")?.id).toBe("file:/b");
  expect(neighbourOf(tabs, "file:/b")?.id).toBe("file:/a");
  expect(neighbourOf([changes], "changes")).toBeNull();
});

test("diff lines carry the number a person would name them by", () => {
  const rows = numberDiffLines(
    [
      "--- a/app.py",
      "+++ b/app.py",
      "@@ -10,3 +10,3 @@",
      " same",
      "-old",
      "+new",
      "@@ -40 +41,2 @@",
      "+more",
    ].join("\n"),
  );
  expect(rows.map((row) => row.line)).toEqual([
    null,
    null,
    null,
    10,
    11,
    11,
    null,
    41,
  ]);
});

test("the tree puts folders first and keeps each file's own path", () => {
  const file = (path: string) => ({
    path: `/mnt/user-data/${path}`,
    size: 1,
    modified: 0,
  });
  const files = [
    file("workspace/zeta.md"),
    file("workspace/shop/app.py"),
    file("outputs/report.md"),
  ];
  const tree = buildFileTree(files);
  expect(tree.map((node) => node.name)).toEqual(["outputs", "workspace"]);
  expect(tree[1]?.children.map((node) => node.name)).toEqual([
    "shop",
    "zeta.md",
  ]);
  expect(tree[1]?.children[0]?.children[0]?.path).toBe(
    "/mnt/user-data/workspace/shop/app.py",
  );
  expect(filterFiles(files, "SHOP/a").map((item) => item.path)).toEqual([
    "/mnt/user-data/workspace/shop/app.py",
  ]);
});

const messages = [
  { type: "human", id: "h1", content: "Build it", run_id: "run-1" },
  {
    type: "ai",
    id: "a1",
    content: "",
    tool_calls: [
      {
        id: "c1",
        name: "write_file",
        args: { path: `${FOLDER}/app.py`, content: "one\ntwo" },
      },
      { id: "c2", name: "run_project_tests", args: { path: FOLDER } },
    ],
  },
  { type: "tool", id: "t1", tool_call_id: "c1", content: "OK" },
  {
    type: "tool",
    id: "t2",
    tool_call_id: "c2",
    status: "error",
    content: "1 failed",
  },
  { type: "human", id: "h2", content: "Fix it", run_id: "run-2" },
  {
    type: "ai",
    id: "a2",
    content: "",
    tool_calls: [
      {
        id: "c3",
        name: "str_replace",
        args: { path: `${FOLDER}/app.py`, old_str: "two", new_str: "three" },
      },
    ],
  },
] as unknown as Message[];

test("the activity list pairs calls with their results per request", () => {
  const turns = collectStepTurns(messages);
  expect(turns.map((turn) => [turn.request, turn.runId])).toEqual([
    ["Build it", "run-1"],
    ["Fix it", "run-2"],
  ]);
  const [write, tests] = turns[0]!.steps;
  expect(write).toMatchObject({
    kind: "edit",
    state: "done",
    diff: "+one\n+two",
  });
  expect(tests).toMatchObject({
    kind: "command",
    state: "failed",
    output: "1 failed",
  });
  expect(turns[1]!.steps[0]).toMatchObject({
    state: "running",
    diff: "-two\n+three",
  });
  expect(
    filterStepTurns(turns, "failed").flatMap((turn) =>
      turn.steps.map((step) => step.name),
    ),
  ).toEqual(["run_project_tests"]);
});

test("runs that one request needed are shown together", () => {
  const said = (type: "human" | "ai", run_id?: string) =>
    ({ type, content: "x", run_id }) as unknown as Message;
  const runs = ["r4", "r3", "r2", "old", "older"].map((run_id) => ({ run_id }));
  const groups = groupByRequest(runs, [
    said("human"),
    said("ai", "r1"),
    said("ai", "r2"),
    said("ai", "r3"),
    said("human"),
    said("ai", "r4"),
  ]);
  expect(groups.map((group) => group.map((run) => run.run_id))).toEqual([
    ["r4"],
    ["r3", "r2"],
    ["old"],
    ["older"],
  ]);
});

test("files written now belong to the request that runs", () => {
  expect(filesTouchedNow(messages)).toEqual([`${FOLDER}/app.py`]);
  expect(filesTouchedNow(messages.slice(0, 5))).toEqual([]);
});
