"use client";

import { PromptInputButton } from "@/components/ai-elements/prompt-input";
import type { Model } from "@/core/models/types";
import type { useModelChoices } from "@/core/models/use-model-choices";
import { cn } from "@/lib/utils";

import {
  ModelPicker,
  ModelPickerContent,
  ModelPickerTrigger,
} from "./model-picker-content";
import { ModelPickerFooter } from "./model-picker-footer";

/** The composer's model button for surfaces that have no room for the full one. */
export function CompactModelSelector({
  className,
  choices,
  threadId,
  open,
  selectedModel,
  onModelSelect,
  onOpenChange,
}: {
  className?: string;
  choices: ReturnType<typeof useModelChoices>;
  threadId: string | null;
  open: boolean;
  selectedModel?: Model;
  onModelSelect: (modelName: string) => void;
  onOpenChange: (open: boolean) => void;
}) {
  if (!selectedModel) {
    return null;
  }

  return (
    <ModelPicker open={open} onOpenChange={onOpenChange}>
      <ModelPickerTrigger asChild>
        <PromptInputButton className={cn("min-w-0 px-2!", className)}>
          <div className="flex min-w-0 flex-col text-left">
            <span className="flex-1 truncate text-left text-xs font-normal">
              {selectedModel.display_name}
            </span>
          </div>
        </PromptInputButton>
      </ModelPickerTrigger>
      <ModelPickerContent
        open={open}
        models={choices.models}
        strategies={choices.strategies}
        selectedModelName={selectedModel.name}
        onModelSelect={onModelSelect}
        footer={<ModelPickerFooter choices={choices} threadId={threadId} />}
      />
    </ModelPicker>
  );
}
