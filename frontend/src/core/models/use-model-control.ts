"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";

import type {
  HumanInputRequest,
  HumanInputResponse,
} from "@/core/messages/human-input";
import { uuid } from "@/core/utils/uuid";

import {
  maySelectModel,
  resolveModelControl,
  type ModelControlDecision,
  type ModelControlScope,
} from "./control";
import { modelControlCopy } from "./control-copy";

type Answer = (response: HumanInputResponse | null) => void;

/** A pending choice owns no agent run; navigation/account changes cancel it. */
export function useModelControl(owner: string, locale: string) {
  const [request, setRequest] = useState<HumanInputRequest | null>(null);
  const [busy, setBusy] = useState(false);
  const answer = useRef<Answer | null>(null);
  const generation = useRef(0);
  const abort = useRef<AbortController | null>(null);
  const copy = modelControlCopy(locale);

  useEffect(
    () => () => {
      generation.current += 1;
      abort.current?.abort();
      abort.current = null;
      answer.current?.(null);
      answer.current = null;
      setRequest(null);
      setBusy(false);
    },
    [owner],
  );

  const choose = useCallback((response: HumanInputResponse | null) => {
    answer.current?.(response);
    answer.current = null;
    setRequest(null);
  }, []);

  const prepare = useCallback(
    async (text: string): Promise<ModelControlDecision | null> => {
      if (!maySelectModel(text)) return null;
      if (abort.current)
        throw new Error("A model selection is already pending.");
      const epoch = generation.current;
      const controller = new AbortController();
      abort.current = controller;
      setBusy(true);
      const selection: { model_name?: string; scope?: ModelControlScope } = {};
      try {
        for (let attempt = 0; attempt < 4; attempt++) {
          const result = await resolveModelControl(
            text,
            selection,
            controller.signal,
          );
          if (epoch !== generation.current)
            throw new Error("model-selection-cancelled");
          if (result.status === "none") return null;
          if (result.status === "resolved") return result;
          const needsScope = result.scope === null;
          const choices = needsScope
            ? [
                { name: "task", label: copy.scopeChoices.task },
                { name: "turn", label: copy.scopeChoices.turn },
                {
                  name: "conversation",
                  label: copy.scopeChoices.conversation,
                },
              ]
            : result.candidates;
          const response = await new Promise<HumanInputResponse | null>(
            (resolve) => {
              answer.current = resolve;
              setRequest({
                version: 1,
                kind: "human_input_request",
                source: "model_selection",
                request_id: uuid(),
                title: copy.title,
                question: needsScope
                  ? copy.scopeQuestion
                  : result.status === "unavailable"
                    ? copy.unavailable(result.query)
                    : copy.ambiguous(result.query),
                context: needsScope ? undefined : copy.waitsForChoice,
                input_mode: needsScope ? "single_choice" : "choice_with_other",
                options: [
                  ...choices.map((item) => ({
                    id: item.name,
                    value: item.name,
                    label: item.label,
                  })),
                  {
                    id: "cancel",
                    value: "__cancel__",
                    label: copy.cancel,
                  },
                ],
              });
            },
          );
          if (
            !response ||
            response.value === "__cancel__" ||
            epoch !== generation.current
          )
            throw new Error("model-selection-cancelled");
          if (needsScope) selection.scope = response.value as ModelControlScope;
          else selection.model_name = response.value;
        }
        throw new Error(copy.stillUnclear);
      } catch (error) {
        if (
          epoch === generation.current &&
          !controller.signal.aborted &&
          !(
            error instanceof Error &&
            error.message === "model-selection-cancelled"
          )
        ) {
          toast.error(
            error instanceof Error ? error.message : copy.checkFailed,
          );
        }
        throw error;
      } finally {
        if (epoch === generation.current) {
          abort.current = null;
          setBusy(false);
          setRequest(null);
        }
      }
    },
    [copy],
  );

  return { request, busy, prepare, choose };
}
