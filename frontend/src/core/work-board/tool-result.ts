/**
 * The board's chat tools as the chat reads them. `propose_work` answers with
 * JSON that names the item it created or revised, or with `{"error": …}`, and
 * `tell_work` names the item that got the user's words the same way.
 * `check_work` is a plain text read and needs only a label.
 */

import { parseToolResultRecord } from "@/core/messages/tool-result";

export const PROPOSE_WORK_TOOL_NAME = "propose_work";
export const TELL_WORK_TOOL_NAME = "tell_work";
export const CHECK_WORK_TOOL_NAME = "check_work";

/** What the card shows until the live item has loaded, and after a deletion. */
export interface ProposedWork {
  id: string;
  key: string;
  title: string;
}

/** The item of a `propose_work` or `tell_work` result; null for errors and anything else. */
export function parseProposeWorkResult(content: unknown): ProposedWork | null {
  const value = parseToolResultRecord(content);
  if (!value || "error" in value) return null;
  const item = value.work_item;
  if (typeof item !== "object" || item === null) return null;
  const { id, key, title } = item as Record<string, unknown>;
  if (typeof id !== "string" || !id) return null;
  return {
    id,
    key: typeof key === "string" ? key : "",
    title: typeof title === "string" ? title : "",
  };
}
