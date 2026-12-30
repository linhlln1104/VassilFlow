"use client";

import { UploadIcon } from "lucide-react";
import { type ChangeEvent, useRef, useState } from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { importAgentPackage } from "@/core/agents/api";
import { useImportAgentPackage, useRefreshAgents } from "@/core/agents/hooks";
import { changeEach } from "@/core/agents/manage";
import { useI18n } from "@/core/i18n/hooks";

import { agentErrorText } from "./agent-error";

function nameInPackage(value: unknown): string {
  const name = (value as { agent?: { name?: unknown } | null } | null)?.agent
    ?.name;
  return typeof name === "string" ? name : "";
}

/**
 * Imports agents from exported files. One file asks for the identifier; with
 * several, each keeps its own, and one that is in use is refused.
 */
export function AgentImportButton() {
  const { t } = useI18n();
  const importOne = useImportAgentPackage();
  const refresh = useRefreshAgents();
  const fileInput = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [document, setDocument] = useState<unknown>(null);
  const [name, setName] = useState("");

  async function handleFiles(event: ChangeEvent<HTMLInputElement>) {
    const files = [...(event.target.files ?? [])];
    event.target.value = "";
    if (files.length === 1) {
      try {
        const parsed: unknown = JSON.parse(await files[0]!.text());
        setDocument(parsed);
        setName(nameInPackage(parsed));
      } catch {
        toast.error(t.agents.importInvalidFile);
      }
      return;
    }
    if (files.length === 0) return;
    setBusy(true);
    const result = await changeEach(files, async (file) => {
      let parsed: unknown;
      try {
        parsed = JSON.parse(await file.text());
      } catch {
        throw new Error(t.agents.importInvalidFile);
      }
      await importAgentPackage(parsed);
    });
    setBusy(false);
    refresh();
    if (result.done.length > 0)
      toast.success(t.agents.manage.importedMany(result.done.length));
    for (const { item, error } of result.failed)
      toast.error(`${item.name}: ${agentErrorText(error, t)}`);
  }

  async function handleImport() {
    try {
      await importOne.mutateAsync({
        agentPackage: document,
        name: name.trim() || undefined,
      });
      toast.success(t.agents.importSuccess);
      setDocument(null);
    } catch (error) {
      toast.error(agentErrorText(error, t));
    }
  }

  return (
    <>
      <input
        ref={fileInput}
        className="hidden"
        type="file"
        multiple
        accept="application/json,.json"
        onChange={(event) => void handleFiles(event)}
      />
      <Button
        variant="outline"
        disabled={busy}
        onClick={() => fileInput.current?.click()}
      >
        <UploadIcon />
        {t.agents.importAgent}
      </Button>
      <Dialog
        open={document !== null}
        onOpenChange={(open) => !open && setDocument(null)}
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{t.agents.importTitle}</DialogTitle>
            <DialogDescription>{t.agents.importDescription}</DialogDescription>
          </DialogHeader>
          <div className="grid gap-2">
            <label htmlFor="agent-import-name" className="text-sm font-medium">
              {t.agents.importName}
            </label>
            <Input
              id="agent-import-name"
              value={name}
              onChange={(event) => setName(event.target.value)}
              placeholder={t.agents.nameStepPlaceholder}
            />
          </div>
          <DialogFooter>
            <Button
              variant="outline"
              onClick={() => setDocument(null)}
              disabled={importOne.isPending}
            >
              {t.common.cancel}
            </Button>
            <Button
              onClick={() => void handleImport()}
              disabled={importOne.isPending || !name.trim()}
            >
              {importOne.isPending ? t.common.loading : t.agents.importAgent}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}
