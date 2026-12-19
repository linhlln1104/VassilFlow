import {
  useCallback,
  useEffect,
  useRef,
  useState,
  useSyncExternalStore,
} from "react";

import {
  appendSpeechTranscript,
  getSpeechRecognitionConstructor,
  getSpeechRecognitionLanguage,
  mapSpeechRecognitionError,
  readSpeechRecognitionTranscript,
  shouldRestartSpeechRecognition,
  type BrowserSpeechRecognition,
  type SpeechRecognitionErrorKind,
} from "./speech-recognition";

const RESTART_DELAY_MS = 150;

const subscribeToNothing = () => () => undefined;
const readRecognition = () => getSpeechRecognitionConstructor(window);

/**
 * Dictates into a text field through the browser's speech recognition.
 * Browsers end a session after a pause, so it restarts until stopped.
 */
export function useBrowserDictation({
  locale,
  text,
  setText,
  disabled,
  onError,
}: {
  locale: string;
  text: string;
  setText: (text: string) => void;
  disabled: boolean;
  onError: (kind: SpeechRecognitionErrorKind) => void;
}) {
  // The server cannot know the browser, so hydration starts without support.
  const Recognition = useSyncExternalStore(
    subscribeToNothing,
    readRecognition,
    () => null,
  );
  const [listening, setListening] = useState(false);
  const activeRef = useRef<BrowserSpeechRecognition | null>(null);
  const restartTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const handlersRef = useRef({ setText, onError });
  handlersRef.current = { setText, onError };

  /** Ends dictation at once and ignores anything still being recognised. */
  const abort = useCallback(() => {
    if (restartTimerRef.current !== null) {
      clearTimeout(restartTimerRef.current);
      restartTimerRef.current = null;
    }
    const recognition = activeRef.current;
    activeRef.current = null;
    setListening(false);
    if (!recognition) {
      return;
    }
    recognition.onend = null;
    recognition.onerror = null;
    recognition.onresult = null;
    try {
      recognition.abort();
    } catch {
      // Some browsers throw when the recognizer has already ended.
    }
  }, []);

  const listen = useCallback(
    (baseText: string) => {
      if (!Recognition) {
        return;
      }
      const recognition = new Recognition();
      let latestText = baseText;
      let lastError: SpeechRecognitionErrorKind | null = null;
      recognition.continuous = true;
      recognition.interimResults = true;
      recognition.maxAlternatives = 1;
      recognition.lang = getSpeechRecognitionLanguage(
        locale,
        navigator.language,
      );
      recognition.onresult = (event) => {
        latestText = appendSpeechTranscript(
          baseText,
          readSpeechRecognitionTranscript(event.results).text,
        );
        handlersRef.current.setText(latestText);
      };
      recognition.onerror = (event) => {
        lastError = mapSpeechRecognitionError(event.error);
        if (
          lastError !== "cancelled" &&
          !shouldRestartSpeechRecognition(lastError)
        ) {
          handlersRef.current.onError(lastError);
        }
      };
      recognition.onend = () => {
        if (!shouldRestartSpeechRecognition(lastError)) {
          abort();
          return;
        }
        activeRef.current = null;
        restartTimerRef.current = setTimeout(
          () => listen(latestText),
          RESTART_DELAY_MS,
        );
      };
      activeRef.current = recognition;
      try {
        recognition.start();
        setListening(true);
      } catch {
        abort();
        handlersRef.current.onError("unknown");
      }
    },
    [Recognition, abort, locale],
  );

  /** Ends dictation but keeps the words the browser is still finishing. */
  const stop = useCallback(() => {
    const recognition = activeRef.current;
    if (!recognition) {
      abort();
      return;
    }
    recognition.onend = abort;
    recognition.onerror = null;
    try {
      recognition.stop();
    } catch {
      abort();
    }
  }, [abort]);

  const toggle = useCallback(() => {
    if (listening) {
      stop();
    } else if (!disabled) {
      listen(text);
    }
  }, [disabled, listen, listening, stop, text]);

  useEffect(() => {
    if (disabled) {
      abort();
    }
  }, [abort, disabled]);

  useEffect(() => abort, [abort]);

  return { supported: Recognition !== null, listening, toggle, abort };
}
