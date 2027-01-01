"use client";

import type { Message } from "@langchain/langgraph-sdk";
import { useCallback, useEffect, useState } from "react";

import { usePromptInputController } from "@/components/ai-elements/prompt-input";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { useI18n } from "@/core/i18n/hooks";
import type { FileInMessage } from "@/core/messages/utils";
import { textOfMessage } from "@/core/threads/utils";

/**
 * Keeps a failed send on screen and lets the user put its text and its
 * already-uploaded files back into the composer.
 */
export function useFailedSubmission({
  threadId,
  submissionError,
  cutOffByRestart = false,
  recoverableMessage,
  disabled,
}: {
  threadId: string;
  submissionError: string | null;
  cutOffByRestart?: boolean;
  recoverableMessage: Message | undefined;
  disabled: boolean;
}) {
  const { t } = useI18n();
  const { textInput } = usePromptInputController();
  const [restoredFiles, setRestoredFiles] = useState<FileInMessage[]>([]);

  useEffect(() => setRestoredFiles([]), [threadId]);

  /**
   * Message data for the resend; call it once, when sending. Only files are
   * restored: quotes and references are granted per send, so the user attaches
   * them again.
   */
  const takeRestoredFiles = useCallback(():
    | { files: FileInMessage[] }
    | undefined => {
    if (restoredFiles.length === 0) return undefined;
    setRestoredFiles([]);
    return { files: restoredFiles };
  }, [restoredFiles]);

  const notice =
    submissionError || cutOffByRestart || restoredFiles.length > 0 ? (
      <>
        {cutOffByRestart && !submissionError && (
          <Alert className="mb-3">
            <AlertTitle>{t.conversation.cutOffByRestart}</AlertTitle>
            <AlertDescription>
              {t.conversation.cutOffByRestartHelp}
            </AlertDescription>
          </Alert>
        )}
        {submissionError && (
          <Alert variant="destructive" className="mb-3">
            <AlertTitle>{t.conversation.runFailed}</AlertTitle>
            <AlertDescription>
              <p>{submissionError}</p>
              {recoverableMessage && !textInput.value.trim() && (
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  disabled={disabled}
                  onClick={() => {
                    const files = recoverableMessage.additional_kwargs?.files;
                    textInput.setInput(textOfMessage(recoverableMessage) ?? "");
                    setRestoredFiles(
                      Array.isArray(files) ? (files as FileInMessage[]) : [],
                    );
                  }}
                >
                  {t.conversation.restoreMessage}
                </Button>
              )}
            </AlertDescription>
          </Alert>
        )}
        {restoredFiles.length > 0 && (
          <p className="text-muted-foreground mb-2 text-xs">
            {t.conversation.restoredFiles}:{" "}
            {restoredFiles.map((file) => file.filename).join(", ")}
          </p>
        )}
      </>
    ) : null;

  return { notice, takeRestoredFiles };
}
