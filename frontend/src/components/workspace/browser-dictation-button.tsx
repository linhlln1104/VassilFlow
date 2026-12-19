"use client";

import { MicIcon, SquareIcon } from "lucide-react";
import { useCallback, useEffect, useRef } from "react";
import { toast } from "sonner";

import { PromptInputButton } from "@/components/ai-elements/prompt-input";
import { useI18n } from "@/core/i18n/hooks";
import type { SpeechRecognitionErrorKind } from "@/core/voice-input/speech-recognition";
import { useBrowserDictation } from "@/core/voice-input/use-browser-dictation";
import { cn } from "@/lib/utils";

import { Tooltip } from "./tooltip";

/**
 * Dictation through the browser's own speech service, for Gateways without a
 * transcription service. Any edit of the draft from elsewhere ends it.
 */
export function BrowserDictationButton({
  text,
  setText,
  disabled,
  onStart,
}: {
  text: string;
  setText: (text: string) => void;
  disabled: boolean;
  onStart: () => void;
}) {
  const { t, locale } = useI18n();
  const dictatedRef = useRef(text);
  const handleText = useCallback(
    (value: string) => {
      dictatedRef.current = value;
      setText(value);
    },
    [setText],
  );
  const handleError = useCallback(
    (kind: SpeechRecognitionErrorKind) => {
      const messages: Partial<Record<SpeechRecognitionErrorKind, string>> = {
        permission_denied: t.inputBox.voiceInputPermissionDenied,
        microphone_unavailable: t.inputBox.voiceInputMicrophoneUnavailable,
        unsupported_language: t.inputBox.dictationUnsupportedLanguage,
        network: t.inputBox.dictationNetworkError,
      };
      toast.error(messages[kind] ?? t.inputBox.voiceInputFailed);
    },
    [t],
  );
  const { supported, listening, toggle, abort } = useBrowserDictation({
    locale,
    text,
    setText: handleText,
    disabled,
    onError: handleError,
  });

  useEffect(() => {
    if (listening && text !== dictatedRef.current) abort();
  }, [abort, listening, text]);

  if (!supported) return null;

  return (
    <Tooltip
      content={
        <span className="block max-w-72">
          {listening
            ? t.inputBox.dictationListening
            : t.inputBox.dictationStart}
        </span>
      }
    >
      <PromptInputButton
        aria-label={
          listening
            ? t.inputBox.voiceInputStopLabel
            : t.inputBox.voiceInputStartLabel
        }
        aria-pressed={listening}
        className={cn(
          "size-8 rounded-full p-0! max-sm:size-11",
          listening && "text-primary bg-primary/10 hover:bg-primary/15",
        )}
        data-testid="browser-dictation-button"
        disabled={disabled}
        onClick={() => {
          dictatedRef.current = text;
          if (!listening) onStart();
          toggle();
        }}
      >
        {listening ? (
          <SquareIcon className="size-4 fill-current" />
        ) : (
          <MicIcon className="size-4" />
        )}
      </PromptInputButton>
    </Tooltip>
  );
}
