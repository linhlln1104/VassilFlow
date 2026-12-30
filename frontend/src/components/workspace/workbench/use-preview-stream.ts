"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { type PreviewRun, previewStreamURL } from "./preview-api";
import type { PartRect, PreviewElement, PreviewInput } from "./preview-input";

export type PreviewNews =
  | ({ type: "state" } & PreviewRun)
  | { type: "url"; path: string; title: string }
  | {
      type: "dialog";
      kind: "alert" | "confirm" | "prompt" | null;
      message?: string;
      value?: string;
    }
  | {
      type: "choices";
      options: { label: string; disabled: boolean }[];
      selected: number;
      rect: PartRect;
    }
  | { type: "element"; pick: boolean; element: PreviewElement | null }
  | { type: "copied"; text: string };

export type PreviewConnection = "connecting" | "open" | "lost";

const HANDSHAKE_WAIT_MS = 10_000;
const RETRY_DELAYS_MS = [500, 2000, 5000];

/**
 * The pictures and news of one run, and the way back for what the user does.
 *
 * Tries again a few times when the connection breaks. A run that ended says so
 * itself, and then there is nothing to connect to.
 */
export function usePreviewStream(
  threadId: string,
  runId: string | null,
  onPicture: (picture: Blob) => void,
  onNews: (news: PreviewNews) => void,
) {
  const [connection, setConnection] = useState<PreviewConnection>("connecting");
  const [round, setRound] = useState(0);
  const socketRef = useRef<WebSocket | null>(null);
  const handlersRef = useRef({ onPicture, onNews });
  handlersRef.current = { onPicture, onNews };

  useEffect(() => {
    if (!runId) return;
    let over = false;
    let failures = 0;
    let retry: number | undefined;
    let deadline: number | undefined;
    let drop: (() => void) | undefined;

    const connect = () => {
      const socket = new WebSocket(previewStreamURL(threadId, runId));
      socket.binaryType = "blob";
      socketRef.current = socket;
      setConnection("connecting");
      // An attempt that is given up must not change anything later.
      let current = true;
      drop = () => {
        current = false;
        window.clearTimeout(deadline);
        if (socketRef.current === socket) socketRef.current = null;
        socket.close();
      };
      const fail = () => {
        if (!current) return;
        drop?.();
        if (over) return;
        const delay = RETRY_DELAYS_MS[failures++];
        if (delay === undefined) setConnection("lost");
        else retry = window.setTimeout(connect, delay);
      };
      deadline = window.setTimeout(fail, HANDSHAKE_WAIT_MS);
      socket.onopen = () => {
        if (!current) return;
        window.clearTimeout(deadline);
        setConnection("open");
      };
      socket.onmessage = (message: MessageEvent<Blob | string>) => {
        if (!current) return;
        // The run is there, so a later break counts from the start again.
        failures = 0;
        if (typeof message.data !== "string") {
          handlersRef.current.onPicture(message.data);
          return;
        }
        let news: PreviewNews;
        try {
          news = JSON.parse(message.data) as PreviewNews;
        } catch {
          return;
        }
        if (news.type === "state" && news.state === "ended") over = true;
        handlersRef.current.onNews(news);
      };
      socket.onclose = fail;
      socket.onerror = fail;
    };
    connect();
    return () => {
      over = true;
      window.clearTimeout(retry);
      drop?.();
    };
  }, [threadId, runId, round]);

  const send = useCallback((input: PreviewInput) => {
    const socket = socketRef.current;
    if (socket?.readyState === WebSocket.OPEN) {
      socket.send(JSON.stringify(input));
    }
  }, []);
  const reconnect = useCallback(() => setRound((value) => value + 1), []);

  return { connection, send, reconnect };
}
