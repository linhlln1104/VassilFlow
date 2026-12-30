"use client";

import {
  CheckIcon,
  Loader2Icon,
  PencilIcon,
  PlayIcon,
  RotateCcwIcon,
  SendIcon,
  SquareIcon,
  CheckCheckIcon,
  CornerDownRightIcon,
  HourglassIcon,
  MessageSquareIcon,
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
import {
  baseKeys,
  canFollow,
  itemActions,
  openBases,
  openObjection,
  partFiles,
  pickedLeft,
  pointNotes,
  waitOf,
} from "@/core/work-board/board";
import {
  useAcceptWorkItem,
  useDeclineWorkItem,
  useRedoWorkItem,
  useStartWorkItem,
  useStopWorkItem,
  useTakeWorkPart,
} from "@/core/work-board/hooks";
import {
  usePickedLeft,
  usePickedPoints,
} from "@/core/work-board/picked-points";
import type { WorkItem, WorkItemDetail } from "@/core/work-board/types";

import type { WorkLookups } from "./use-work-lookups";
import { WorkFollowDialog, type FollowUp } from "./work-follow-dialog";
import { WorkFileList } from "./work-item-result";
import { errorDescription } from "./work-item-state";
import { Field } from "./work-pickers";

export const MAX_NOTES = 8000;

/**
 * Unsent notes by item. A chat message leaves the DOM when it scrolls away,
 * and the board, the inbox and the chat show the same item.
 */
export const unsentNotes = new Map<string, string>();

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
 * Takes a blocked part as it is, and shows its files so far. The item's own
 * buttons and notes stay with the item.
 */
export function WorkPartTake({ part }: { part: WorkItem }) {
  const { t } = useI18n();
  const a = t.workBoard.actions;
  const take = useTakeWorkPart();
  const filesId = useId();
  const [filesOpen, setFilesOpen] = useState(false);
  if (part.can_take !== true) return null;
  const files = partFiles(part);
  return (
    <div className="flex min-w-0 flex-col gap-2" data-testid="work-part-take">
      <div className="flex flex-wrap items-center gap-2">
        <Button
          type="button"
          size="sm"
          variant="outline"
          // Several parts can offer the same.
          aria-label={`${take.isPending ? a.taking : a.take} (${part.key})`}
          disabled={take.isPending}
          onClick={() =>
            take.mutate(part.id, {
              onSuccess: () => toast.success(a.taken),
              onError: (error) =>
                toast.error(a.takeFailed, {
                  description: errorDescription(error),
                }),
            })
          }
        >
          <BusyIcon busy={take.isPending} icon={CheckIcon} />
          {take.isPending ? a.taking : a.take}
        </Button>
        {files.length > 0 && (
          <Button
            type="button"
            size="sm"
            variant="ghost"
            aria-expanded={filesOpen}
            aria-controls={filesId}
            onClick={() => setFilesOpen((open) => !open)}
          >
            {filesOpen ? a.hideFiles : a.showFiles(files.length)}
          </Button>
        )}
      </div>
      <div id={filesId} hidden={!filesOpen}>
        {filesOpen && (
          <WorkFileList files={files} threadId={part.home_thread_id} />
        )}
      </div>
    </div>
  );
}

/**
 * Everything the user can do with an item in its present state, for the chat
 * card and the board's sheet. A click is the user's consent; the buttons call
 * the board directly and never a model. `trailing` shares the button row.
 * `onDoHere` hands a proposal back to the agent of the chat once it is dropped.
 */
export function WorkItemActions({
  item,
  lookups,
  onEdit,
  onDoHere,
  trailing,
}: {
  item: WorkItemDetail;
  lookups: WorkLookups;
  /** Opens the editor of a proposal. */
  onEdit: () => void;
  onDoHere?: () => void;
  trailing?: ReactNode;
}) {
  const { t } = useI18n();
  const a = t.workBoard.actions;
  const s = t.workBoard.sheet;
  const f = t.workBoard.follow;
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
  /** Files that the user has to decide about, and what accepting was to lead to. */
  const [changed, setChanged] = useState<{
    files: readonly string[];
    fixLater: boolean;
  } | null>(null);
  const [followUp, setFollowUp] = useState<FollowUp | null>(null);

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
  const picks = usePickedPoints(item);
  const picked = can.accept ? picks.chosen.length : 0;
  const left = usePickedLeft(item);
  // A server that sends no list of open points opens no follow-up either.
  const laterToo = picked > 0 && Array.isArray(item.left);
  // Words in a closed box are not sent behind the user's back.
  const notesToSend = pointNotes(
    picked > 0 ? picks.chosen : [],
    showNotes ? notes : "",
    { file: t.workBoard.points.file, fix: t.workBoard.points.fix },
  );
  const tooLong = notesToSend.length > MAX_NOTES;
  const canSend = notesToSend !== "" && !tooLong && !busy;
  const needsAssignee =
    !item.parent_id &&
    !can.start &&
    !can.approve &&
    !can.stop &&
    !can.runNow &&
    (["backlog", "todo"].includes(item.status) ||
      (item.status === "blocked" && waitOf(item) !== "acceptance"));

  const setNotes = (value: string) => {
    setNotesState(value);
    if (value) unsentNotes.set(item.id, value);
    else unsentNotes.delete(item.id);
  };

  const failed = (title: string) => (error: unknown) =>
    toast.error(title, { description: errorDescription(error) });

  const doStart = (acceptance?: boolean) =>
    start.mutate(
      { itemId: item.id, acceptance },
      {
        onSuccess: (started) =>
          toast.success(
            waitOf(started) === "items"
              ? a.waits
              : can.approve
                ? a.approved
                : s.started,
          ),
        onError: failed(can.approve ? a.approveFailed : s.startFailed),
      },
    );
  /** It waits for this one too, or with an empty list of open ones runs now. */
  const doStartAfter = (other: string | null) =>
    start.mutate(
      {
        itemId: item.id,
        after: [
          ...(item.waits_for ?? [])
            .filter(
              ({ state }) =>
                state === "ready" || (other !== null && state === "open"),
            )
            .map(({ id }) => id),
          ...(other === null ? [] : [other]),
        ],
      },
      {
        onSuccess: () => toast.success(other === null ? s.started : a.waits),
        onError: failed(s.startFailed),
      },
    );
  const startsAfter = start.isPending ? start.variables.after : undefined;
  const takesByItself = start.isPending && start.variables.acceptance === false;

  const doDecline = (then?: () => void) =>
    decline.mutate(item.id, {
      onSuccess: then ?? (() => toast.success(a.dropped)),
      onError: failed(a.dropFailed),
    });

  /** With `fixLater` the picked points go into a new item once this is done. */
  const doAccept = (keepBoth: boolean, fixLater: boolean) =>
    accept.mutate(
      {
        itemId: item.id,
        keepBoth,
        fixLater: fixLater ? picks.chosen : undefined,
      },
      {
        onSuccess: (accepted) => {
          setChanged(null);
          toast.success(a.accepted);
          if (!fixLater) return;
          picks.clear();
          setFollowUp({
            item: { ...accepted, subtasks: item.subtasks },
            points: pickedLeft(accepted, picks.chosen),
          });
        },
        onError: (error) => {
          if (error instanceof WorkFilesChangedError) {
            setChanged({ files: error.files, fixLater });
            return;
          }
          failed(a.acceptFailed)(error);
        },
      },
    );

  const openNotes = () => {
    if (redoOpen) {
      document.getElementById(notesId)?.focus();
      return;
    }
    setRedoClicked(true);
    setRedoOpen(true);
  };

  const sendNotes = () => {
    if (!canSend) return;
    redo.mutate(
      { itemId: item.id, notes: notesToSend },
      {
        onSuccess: () => {
          setNotes("");
          picks.clear();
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
      onClick={() => doStart()}
    >
      <BusyIcon busy={start.isPending && !startsAfter} icon={PlayIcon} />
      {start.isPending && !startsAfter
        ? s.starting
        : item.status === "blocked"
          ? s.resume
          : s.start}
    </Button>
  );

  return (
    <div className="flex flex-col gap-3" data-testid="work-item-actions">
      {showNotes && (
        <form
          onSubmit={(event) => {
            event.preventDefault();
            sendNotes();
          }}
          className="flex flex-col gap-2"
        >
          <Field
            id={notesId}
            label={
              answering ? a.answerLabel : picked > 0 ? a.addNote : a.redoLabel
            }
          >
            <Textarea
              id={notesId}
              value={notes}
              rows={3}
              maxLength={MAX_NOTES}
              // Opened with the Redo button; an answer box is simply there.
              autoFocus={!answering && redoClicked}
              // The field may hold a first sentence; go on after it.
              onFocus={({ currentTarget: field }) => {
                if (field.selectionEnd === 0) {
                  field.setSelectionRange(
                    field.value.length,
                    field.value.length,
                  );
                }
              }}
              placeholder={answering ? a.answerPlaceholder : a.redoPlaceholder}
              onChange={(event) => setNotes(event.target.value)}
            />
          </Field>
          <div className="flex flex-wrap items-center gap-2">
            {/* With points picked, the button below sends them and this text. */}
            {picked === 0 && (
              <Button type="submit" size="sm" disabled={!canSend}>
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
            )}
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
          <Button
            type="button"
            size="sm"
            disabled={busy}
            onClick={() => doStart()}
          >
            <BusyIcon
              busy={start.isPending && !takesByItself && !startsAfter}
              icon={PlayIcon}
            />
            {start.isPending && !takesByItself && !startsAfter
              ? a.approving
              : a.approve}
          </Button>
        )}
        {can.approve && item.acceptance && (
          <Button
            type="button"
            size="sm"
            variant="outline"
            title={a.approveAndTakeHint}
            disabled={busy}
            onClick={() => doStart(false)}
          >
            <BusyIcon busy={takesByItself} icon={CheckCheckIcon} />
            {takesByItself ? a.approving : a.approveAndTake}
          </Button>
        )}
        {can.runNow && (
          <Button
            type="button"
            size="sm"
            variant="outline"
            title={a.runNowHint(baseKeys(openBases(item)))}
            disabled={busy}
            onClick={() => doStartAfter(null)}
          >
            <BusyIcon busy={start.isPending} icon={PlayIcon} />
            {start.isPending ? s.starting : a.runNow}
          </Button>
        )}
        {(can.approve || can.start) &&
          item.could_wait_for?.slice(0, 3).map((other) => (
            <Button
              key={other.id}
              type="button"
              size="sm"
              variant="outline"
              title={other.title}
              disabled={busy}
              onClick={() => doStartAfter(other.id)}
            >
              <BusyIcon
                busy={startsAfter?.includes(other.id) ?? false}
                icon={HourglassIcon}
              />
              {a.waitFor(other.key)}
            </Button>
          ))}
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
            variant={showNotes || picked > 0 ? "outline" : "default"}
            title={laterToo ? f.acceptLaterHint : undefined}
            disabled={busy}
            onClick={() => doAccept(false, laterToo)}
          >
            <BusyIcon busy={accept.isPending} icon={CheckIcon} />
            {accept.isPending
              ? a.accepting
              : laterToo
                ? f.acceptLater
                : a.accept}
          </Button>
        )}
        {/* It stays while the box is open: without it Drop would move under
            the pointer, where a double click hits it. */}
        {can.redo && !answering && picked > 0 && (
          <>
            <Button
              type="button"
              size="sm"
              disabled={!canSend}
              onClick={sendNotes}
            >
              <BusyIcon busy={redo.isPending} icon={RotateCcwIcon} />
              {redo.isPending ? a.sending : a.fixPicked(picked)}
            </Button>
            <Button
              type="button"
              size="sm"
              variant="ghost"
              disabled={busy}
              aria-expanded={redoOpen}
              onClick={openNotes}
            >
              <PencilIcon aria-hidden />
              {a.addNote}
            </Button>
          </>
        )}
        {can.redo && !answering && picked === 0 && (
          <Button
            type="button"
            size="sm"
            variant="outline"
            disabled={busy}
            aria-expanded={redoOpen}
            onClick={() => {
              // The agents get the reviewer's notes anyway, so one sentence
              // is enough. It is not kept as the user's own unsent text.
              if (!redoOpen && !notes && openObjection(item)) {
                setNotesState(a.redoObjection);
              }
              openNotes();
            }}
          >
            <RotateCcwIcon aria-hidden />
            {a.redo}
          </Button>
        )}
        {onDoHere && waitOf(item) === "approval" && can.decline && (
          <Button
            type="button"
            size="sm"
            variant="ghost"
            title={a.doHereHint}
            disabled={busy}
            onClick={() => doDecline(onDoHere)}
          >
            <MessageSquareIcon aria-hidden />
            {a.doHere}
          </Button>
        )}
        {can.decline && (
          <Button
            type="button"
            size="sm"
            variant="ghost"
            disabled={busy}
            onClick={() => doDecline()}
          >
            <BusyIcon busy={decline.isPending} icon={XIcon} />
            {decline.isPending ? a.dropping : a.drop}
          </Button>
        )}
        {canFollow(item) && (
          <Button
            type="button"
            size="sm"
            variant={left.chosen.length > 0 ? "default" : "outline"}
            disabled={busy || lookups.loading}
            onClick={() => setFollowUp({ item, points: left.chosen })}
          >
            <CornerDownRightIcon aria-hidden />
            {left.chosen.length > 0
              ? f.startPicked(left.chosen.length)
              : f.start}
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
      {tooLong && (
        <p role="alert" className="text-destructive text-xs">
          {a.notesTooLong}
        </p>
      )}
      {needsAssignee && (
        <p className="text-muted-foreground text-xs">{s.startNeedsAssignee}</p>
      )}
      <FilesChangedDialog
        item={item}
        files={changed?.files ?? null}
        busy={accept.isPending}
        onKeepBoth={() => doAccept(true, changed?.fixLater ?? false)}
        onClose={() => setChanged(null)}
      />
      {/* The form starts from these lists once. */}
      {followUp && !lookups.loading && (
        <WorkFollowDialog
          followUp={followUp}
          lookups={lookups}
          onClose={() => setFollowUp(null)}
          onCreated={() => {
            left.clear();
            setFollowUp(null);
          }}
        />
      )}
    </div>
  );
}
