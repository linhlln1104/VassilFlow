"use client";

import { useEffect, useId, useRef, useState } from "react";
import { toast } from "sonner";

import { usePromptInputController } from "@/components/ai-elements/prompt-input";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { useI18n } from "@/core/i18n/hooks";
import { isIMEComposing } from "@/lib/ime";

import { useMaybeSidecar } from "../sidecar/context";

/**
 * A remark on one place in the result.
 *
 * The place travels as a quote and the remark becomes text in the chat box, so
 * the user sees and can change what will be sent.
 */
export function RemarkBox({
  where,
  quote,
  onClose,
}: {
  /** Names the place, such as `app.py:L12`. */
  where: string;
  quote: string;
  onClose: () => void;
}) {
  const { t } = useI18n();
  const { textInput } = usePromptInputController();
  const sidecar = useMaybeSidecar();
  const [remark, setRemark] = useState("");
  const fieldRef = useRef<HTMLTextAreaElement | null>(null);
  const id = useId();

  useEffect(() => {
    fieldRef.current?.focus();
  }, []);

  const add = () => {
    const text = remark.trim();
    if (!text) return;
    sidecar?.addContextToConversation({
      type: "referenced_message",
      role: "assistant",
      label: where,
      content: quote,
    });
    const before = textInput.value.trimEnd();
    textInput.setInput(`${before ? `${before}\n` : ""}${where}: ${text}`);
    toast.success(t.workbench.remark.added);
    onClose();
  };

  return (
    <div className="bg-background my-1 flex flex-col gap-2 rounded-lg border p-2 font-sans whitespace-normal shadow-sm">
      <label htmlFor={id} className="text-muted-foreground truncate text-xs">
        {t.workbench.remark.label(where)}
      </label>
      <Textarea
        id={id}
        ref={fieldRef}
        value={remark}
        rows={2}
        maxLength={2000}
        placeholder={t.workbench.remark.placeholder}
        className="min-h-14 text-sm"
        onChange={(event) => setRemark(event.target.value)}
        onKeyDown={(event) => {
          event.stopPropagation();
          if (isIMEComposing(event)) return;
          if (event.key === "Escape") {
            event.preventDefault();
            onClose();
          }
          if (event.key === "Enter" && !event.shiftKey) {
            event.preventDefault();
            add();
          }
        }}
      />
      <div className="flex justify-end gap-2">
        <Button size="sm" variant="ghost" onClick={onClose}>
          {t.common.cancel}
        </Button>
        <Button size="sm" disabled={!remark.trim()} onClick={add}>
          {t.workbench.remark.add}
        </Button>
      </div>
    </div>
  );
}
