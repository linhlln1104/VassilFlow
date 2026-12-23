"use client";

import {
  CheckIcon,
  Loader2Icon,
  PencilIcon,
  PlayIcon,
  RotateCcwIcon,
  SendIcon,
  SquareIcon,
  XIcon,
  type LucideIcon,
} from "lucide-react";
import { useId, useState, type ReactNode } from "react";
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
import { Textarea } from "@/components/ui/textarea";
import { useI18n } from "@/core/i18n/hooks";
import { WorkFilesChangedError } from "@/core/work-board/api";
import { itemActions, openObjection, waitOf } from "@/core/work-board/board";
import {
  useAcceptWorkItem,
  useDeclineWorkItem,
  useRedoWorkItem,
  useStartWorkItem,
  useStopWorkItem,
} from "@/core/work-board/hooks";
import type { WorkItem } from "@/core/work-board/types";

import { errorDescription } from "./work-item-state";
import { Field } from "./work-pickers";

const MAX_NOTES = 8000;

/**
 * Unsent notes by item. A chat message leaves the DOM when it scrolls away,
 * and the board and the chat show the same item.
 */
const unsentNotes = new Map<string, string>();

function BusyIcon({ busy, icon: Icon }: { busy: boolean; icon: LucideIcon }) {
  return busy ? (
    <Loader2Icon aria-hidden className="motion-safe:animate-spin" />
  ) : (
    <Icon aria-hidden />
  );
}

function FilesChangedDialog({
  item,
  files,
  busy,
  onKeepBoth,
  onClose,
}: {
  item: WorkItem;
  files: readonly string[] | null;
  busy: boolean;
  onKeepBoth: () => void;
  onClose: () => void;
}) {
  const { t } = useI18n();
  const f = t.workBoard.filesChanged;
  return (
    <Dialog
      open={files !== null}
      onOpenChange={(open) => {
        if (!open) onClose();
      }}
    >
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{f.title}</DialogTitle>
          <DialogDescription>
            {f.body(`outputs/${item.key}/`)}
          </DialogDescription>
        </DialogHeader>
        <ul className="flex max-h-60 flex-col gap-1 overflow-y-auto font-mono text-xs">
          {files?.map((file) => (
            <li key={file} className="break-all">
              {file}
            </li>
          ))}
        </ul>
        <DialogFooter>
          <Button variant="outline" disabled={busy} onClick={onClose}>
            {t.common.cancel}
          </Button>
          <Button disabled={busy} onClick={onKeepBoth}>
            {busy ? f.saving : f.keepBoth}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}

/**
 * Everything the user can do with an item in its present state, for the chat
 * card and the board's sheet. A click is the user's consent; the buttons call
 * the board directly and never a model. `trailing` shares the button row.
 */
export function WorkItemActions({
  item,
  onEdit,
  trailing,
}: {
  item: WorkItem;
  /** Opens the editor of a proposal. */
  onEdit: () => void;
  trailing?: ReactNode;
}) {
  const { t } = useI18n();
  const a = t.workBoard.actions;
  const s = t.workBoard.sheet;
  const start = useStartWorkItem();
  const stop = useStopWorkItem();
  const accept = useAcceptWorkItem();
  const redo = useRedoWorkItem();
  const decline = useDeclineWorkItem();
  const notesId = useId();
  const [notes, setNotesState] = useState(() => unsentNotes.get(item.id) ?? "");
  const [redoOpen, setRedoOpen] = useState(notes !== "");
  // Notes that were still there when the item came back do not take the focus.
  const [redoClicked, setRedoClicked] = useState(false);
  const [changedFiles, setChangedFiles] = useState<readonly string[] | null>(
    null,
  );

  const can = itemActions(item);
  const busy =
    start.isPending ||
    stop.isPending ||
    accept.isPending ||
    redo.isPending ||
    decline.isPending;
  // A question or an error is answered at once; a result is judged first.
  const answering = can.redo && !can.accept;
  const showNotes = can.redo && (answering || redoOpen);
  const needsAssignee =
    !item.parent_id &&
    !can.start &&
    !can.approve &&
    !can.stop &&
    (["backlog", "todo"].includes(item.status) ||
      (item.status === "blocked" && waitOf(item) !== "acceptance"));

  const setNotes = (value: string) => {
    setNotesState(value);
    if (value) unsentNotes.set(item.id, value);
    else unsentNotes.delete(item.id);
  };

  const failed = (title: string) => (error: unknown) =>
    toast.error(title, { description: errorDescription(error) });

  const doStart = () =>
    start.mutate(item.id, {
      onSuccess: () => toast.success(can.approve ? a.approved : s.started),
      onError: failed(can.approve ? a.approveFailed : s.startFailed),
    });

  const doAccept = (keepBoth: boolean) =>
    accept.mutate(
      { itemId: item.id, keepBoth },
      {
        onSuccess: () => {
          setChangedFiles(null);
          toast.success(a.accepted);
        },
        onError: (error) => {
          if (error instanceof WorkFilesChangedError) {
            setChangedFiles(error.files);
            return;
          }
          failed(a.acceptFailed)(error);
        },
      },
    );

  const sendNotes = (event: React.FormEvent) => {
    event.preventDefault();
    const text = notes.trim();
    if (!text || busy) return;
    redo.mutate(
      { itemId: item.id, notes: text },
      {
        onSuccess: () => {
          setNotes("");
          setRedoOpen(false);
          toast.success(a.redoStarted);
        },
        onError: failed(a.redoFailed),
      },
    );
  };

  const startButton = can.start && (
    <Button
      type="button"
      size="sm"
      variant={answering ? "outline" : "default"}
      disabled={busy}
      onClick={doStart}
    >
      <BusyIcon busy={start.isPending} icon={PlayIcon} />
      {start.isPending
        ? s.starting
        : item.status === "blocked"
          ? s.resume
          : s.start}
    </Button>
  );

  return (
    <div className="flex flex-col gap-3" data-testid="work-item-actions">
      {showNotes && (
        <form onSubmit={sendNotes} className="flex flex-col gap-2">
          <Field id={notesId} label={answering ? a.answerLabel : a.redoLabel}>
            <Textarea
              id={notesId}
              value={notes}
              rows={3}
              maxLength={MAX_NOTES}
              // Opened with the Redo button; an answer box is simply there.
              autoFocus={!answering && redoClicked}
              placeholder={answering ? a.answerPlaceholder : a.redoPlaceholder}
              onChange={(event) => setNotes(event.target.value)}
            />
          </Field>
          <div className="flex flex-wrap items-center gap-2">
            <Button type="submit" size="sm" disabled={!notes.trim() || busy}>
              <BusyIcon
                busy={redo.isPending}
                icon={answering ? SendIcon : RotateCcwIcon}
              />
              {redo.isPending
                ? a.sending
                : answering
                  ? a.sendAnswer
                  : a.sendRedo}
            </Button>
            {answering ? (
              startButton
            ) : (
              <Button
                type="button"
                size="sm"
                variant="ghost"
                disabled={busy}
                onClick={() => setRedoOpen(false)}
              >
                {t.common.cancel}
              </Button>
            )}
          </div>
        </form>
      )}
      <div className="flex flex-wrap items-center gap-2">
        {can.approve && (
          <Button type="button" size="sm" disabled={busy} onClick={doStart}>
            <BusyIcon busy={start.isPending} icon={PlayIcon} />
            {start.isPending ? a.approving : a.approve}
          </Button>
        )}
        {waitOf(item) === "approval" && !item.parent_id && (
          <Button
            type="button"
            size="sm"
            variant="outline"
            disabled={busy}
            onClick={onEdit}
          >
            <PencilIcon aria-hidden />
            {a.edit}
          </Button>
        )}
        {can.accept && (
          <Button
            type="button"
            size="sm"
            variant={showNotes ? "outline" : "default"}
            disabled={busy}
            onClick={() => doAccept(false)}
          >
            <BusyIcon busy={accept.isPending} icon={CheckIcon} />
            {accept.isPending ? a.accepting : a.accept}
          </Button>
        )}
        {/* It stays while the box is open: without it Drop would move under
            the pointer, where a double click hits it. */}
        {can.redo && !answering && (
          <Button
            type="button"
            size="sm"
            variant="outline"
            disabled={busy}
            aria-expanded={redoOpen}
            onClick={() => {
              if (redoOpen) {
                document.getElementById(notesId)?.focus();
                return;
              }
              // The agents get the reviewer's notes anyway, so one sentence
              // is enough. It is not kept as the user's own unsent text.
              if (!notes && openObjection(item)) {
                setNotesState(a.redoObjection);
              }
              setRedoClicked(true);
              setRedoOpen(true);
            }}
          >
            <RotateCcwIcon aria-hidden />
            {a.redo}
          </Button>
        )}
        {can.decline && (
          <Button
            type="button"
            size="sm"
            variant="ghost"
            disabled={busy}
            onClick={() =>
              decline.mutate(item.id, {
                onSuccess: () => toast.success(a.dropped),
                onError: failed(a.dropFailed),
              })
            }
          >
            <BusyIcon busy={decline.isPending} icon={XIcon} />
            {decline.isPending ? a.dropping : a.drop}
          </Button>
        )}
        {!answering && startButton}
        {can.stop && (
          <Button
            type="button"
            size="sm"
            variant="outline"
            disabled={busy}
            onClick={() =>
              stop.mutate(item.id, {
                onSuccess: () => toast.success(s.stopped),
                onError: failed(s.stopFailed),
              })
            }
          >
            <BusyIcon busy={stop.isPending} icon={SquareIcon} />
            {stop.isPending ? s.stopping : s.stop}
          </Button>
        )}
        {trailing}
      </div>
      {needsAssignee && (
        <p className="text-muted-foreground text-xs">{s.startNeedsAssignee}</p>
      )}
      <FilesChangedDialog
        item={item}
        files={changedFiles}
        busy={accept.isPending}
        onKeepBoth={() => doAccept(true)}
        onClose={() => setChangedFiles(null)}
      />
    </div>
  );
}
