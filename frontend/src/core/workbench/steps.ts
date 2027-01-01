import type { Message } from "@langchain/langgraph-sdk";

import { getMessageRunId } from "@/core/messages/run-duration";
import { getToolCalls } from "@/core/messages/tool-calls";
import { formatToolDetail } from "@/core/messages/tool-detail-preview";
import { isErrorToolMessage } from "@/core/messages/tool-error";
import { indexToolResults } from "@/core/messages/tool-result";
import {
  extractTextFromMessage,
  findCurrentTurnStartIndex,
  isHiddenFromUIMessage,
} from "@/core/messages/utils";

export type StepKind = "command" | "edit" | "read" | "other";

export interface Step {
  id: string;
  name: string;
  kind: StepKind;
  /** The command, file or question of the call, in one line. */
  subject: string;
  /** What the agent said the call is for. */
  purpose: string;
  /** Changed lines of an edit, as the call names them. */
  diff: string;
  output: string;
  outputTruncated: boolean;
  state: "running" | "done" | "failed";
}

type ToolResult = Message & { tool_call_id?: string };

export interface StepTurn {
  id: string;
  runId: string | null;
  request: string;
  steps: Step[];
}

const KINDS: Record<string, StepKind> = {
  bash: "command",
  run_project_tests: "command",
  run_python: "command",
  try_project_page: "command",
  export_project_zip: "command",
  write_file: "edit",
  str_replace: "edit",
  delete_file: "edit",
  read_file: "read",
  ls: "read",
  glob: "read",
  grep: "read",
};
const SUBJECTS = [
  "command",
  "path",
  "pattern",
  "query",
  "url",
  "title",
  "prompt",
] as const;
const MAX_DIFF_LINES = 200;

function text(value: unknown): string {
  return typeof value === "string" ? value : "";
}

function marked(value: unknown, sign: "+" | "-"): string[] {
  return text(value)
    .split("\n")
    .map((line) => `${sign}${line}`);
}

function diffOf(name: string, args: Record<string, unknown>): string {
  let lines: string[] = [];
  if (name === "write_file") lines = marked(args.content, "+");
  if (name === "run_python" && args.code) lines = text(args.code).split("\n");
  if (name === "str_replace") {
    const edits = Array.isArray(args.edits) ? args.edits : [args];
    lines = edits.flatMap((edit: unknown) => {
      if (typeof edit !== "object" || edit === null) return [];
      const { old_str, new_str } = edit as Record<string, unknown>;
      return [...marked(old_str, "-"), ...marked(new_str, "+"), ""];
    });
    lines.pop();
  }
  return lines.length > MAX_DIFF_LINES
    ? [...lines.slice(0, MAX_DIFF_LINES), "…"].join("\n")
    : lines.join("\n");
}

/** What the agent did in the loaded part of the conversation, one entry per request. */
export function collectStepTurns(messages: readonly Message[]): StepTurn[] {
  const results = indexToolResults(messages as readonly ToolResult[]);
  const lastTurn = findCurrentTurnStartIndex(messages);
  const turns: StepTurn[] = [];
  for (const [index, message] of messages.entries()) {
    if (message.type === "human") {
      if (isHiddenFromUIMessage(message)) continue;
      turns.push({
        id: message.id ?? `turn-${index}`,
        runId: getMessageRunId(message) ?? null,
        request: extractTextFromMessage(message).trim(),
        steps: [],
      });
      continue;
    }
    if (message.type !== "ai") continue;
    const calls = getToolCalls(message);
    if (calls.length === 0) continue;
    if (turns.length === 0) {
      // The page starts in the middle of an answer.
      turns.push({ id: "start", runId: null, request: "", steps: [] });
    }
    const turn = turns.at(-1)!;
    turn.runId ??= getMessageRunId(message) ?? null;
    const owned = results.get(index) ?? [];
    for (const [position, call] of calls.entries()) {
      const args = call.args as Record<string, unknown>;
      const result = owned.find((item) => item.tool_call_id === call.id);
      const output = result
        ? formatToolDetail(extractTextFromMessage(result))
        : { text: "", truncated: false };
      const subject = SUBJECTS.map((key) => text(args[key]).trim()).find(
        Boolean,
      );
      turn.steps.push({
        id: `${message.id ?? index}:${call.id ?? position}`,
        name: call.name,
        kind: KINDS[call.name] ?? "other",
        subject: subject ?? "",
        purpose: text(args.description).trim(),
        diff: diffOf(call.name, args),
        output: output.text,
        outputTruncated: output.truncated,
        // A call of an earlier turn without a result was cut off, not left running.
        state: result
          ? isErrorToolMessage(result)
            ? "failed"
            : "done"
          : index > lastTurn
            ? "running"
            : "failed",
      });
    }
  }
  return turns.filter((turn) => turn.steps.length > 0);
}

export type StepFilter = "all" | "command" | "edit" | "failed";

export function filterStepTurns(
  turns: readonly StepTurn[],
  filter: StepFilter,
): StepTurn[] {
  if (filter === "all") return [...turns];
  return turns
    .map((turn) => ({
      ...turn,
      steps: turn.steps.filter((step) =>
        filter === "failed" ? step.state === "failed" : step.kind === filter,
      ),
    }))
    .filter((turn) => turn.steps.length > 0);
}

/** Files that the newest request has written so far, in the order of their last write. */
export function filesTouchedNow(messages: readonly Message[]): string[] {
  const start = findCurrentTurnStartIndex(messages);
  const turn = collectStepTurns(messages.slice(Math.max(start, 0))).at(-1);
  const paths = (turn?.steps ?? [])
    .filter((step) => step.kind === "edit" && step.state !== "failed")
    .map((step) => step.subject)
    .filter(Boolean);
  return [...new Set(paths.reverse())];
}

/**
 * Joins the runs that belong to one request, given newest first: a request that waited for
 * approvals ran in several parts. Runs of messages that are not loaded stay apart.
 */
export function groupByRequest<T extends { run_id: string }>(
  runs: readonly T[],
  messages: readonly Message[],
): T[][] {
  const requestOf = new Map<string, number>();
  let request = 0;
  for (const message of messages) {
    if (message.type === "human" && !isHiddenFromUIMessage(message)) request++;
    const runId = message.type === "ai" ? getMessageRunId(message) : undefined;
    if (runId && !requestOf.has(runId)) requestOf.set(runId, request);
  }
  const groups: T[][] = [];
  let last: number | undefined;
  for (const run of runs) {
    const of = requestOf.get(run.run_id);
    if (of !== undefined && of === last) groups.at(-1)!.push(run);
    else groups.push([run]);
    last = of;
  }
  return groups;
}
