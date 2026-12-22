import type { Message } from "@langchain/langgraph-sdk";

import { throwGatewayApiError } from "@/core/api/errors";
import { fetch } from "@/core/api/fetcher";
import { getBackendBaseURL } from "@/core/config";
import {
  getMessageEditText,
  isHiddenFromUIMessage,
  stripUploadedFilesTag,
} from "@/core/messages/utils";
import {
  buildThreadMessagesPageUrl,
  flattenThreadHistoryPages,
  parseThreadMessagesPageResponse,
} from "@/core/threads/hooks";

/** The text of the last message the user wrote, or "". */
export function lastUserRequest(messages: readonly Message[]): string {
  for (let index = messages.length - 1; index >= 0; index -= 1) {
    const message = messages[index]!;
    if (message.type !== "human" || isHiddenFromUIMessage(message)) continue;
    const text = stripUploadedFilesTag(getMessageEditText(message)).trim();
    if (text) return text;
  }
  return "";
}

/** The same for a conversation that is not open: its newest page is enough. */
export async function fetchLastUserRequest(threadId: string): Promise<string> {
  const response = await fetch(
    buildThreadMessagesPageUrl(getBackendBaseURL(), threadId, undefined, 100),
  );
  if (!response.ok) {
    await throwGatewayApiError(
      response,
      `Failed to load the conversation: ${response.statusText}`,
    );
  }
  const page = parseThreadMessagesPageResponse(await response.json());
  return lastUserRequest(
    flattenThreadHistoryPages([page]).map((row) => row.content),
  );
}
