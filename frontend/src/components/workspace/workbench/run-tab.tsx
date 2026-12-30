"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeftIcon,
  ArrowRightIcon,
  CirclePlayIcon,
  LoaderCircleIcon,
  MousePointerClickIcon,
  PlayIcon,
  RefreshCwIcon,
  RotateCwIcon,
  SmartphoneIcon,
  SquareIcon,
  SquareTerminalIcon,
  TriangleAlertIcon,
} from "lucide-react";
import {
  type ComponentProps,
  type ReactNode,
  useCallback,
  useEffect,
  useRef,
  useState,
} from "react";
import { toast } from "sonner";

import { Button } from "@/components/ui/button";
import {
  Empty,
  EmptyContent,
  EmptyDescription,
  EmptyHeader,
  EmptyMedia,
  EmptyTitle,
} from "@/components/ui/empty";
import { Input } from "@/components/ui/input";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import { useI18n } from "@/core/i18n/hooks";
import { env } from "@/env";
import { isIMEComposing } from "@/lib/ime";
import { cn } from "@/lib/utils";

import { useThread } from "../messages/context";

import { useWorkbench } from "./context";
import {
  loadPreview,
  loadPreviewOutput,
  type PreviewProgram,
  previewQueryKey,
  type PreviewRun,
  type PreviewStatus,
  startPreview,
  stopPreview,
} from "./preview-api";
import { describeElement, type PreviewElement } from "./preview-input";
import { RemarkBox } from "./remark-box";
import { type Choices, RunScreen, type RunScreenHandle } from "./run-screen";
import { type PreviewNews, usePreviewStream } from "./use-preview-stream";

const isStaticSite = env.NEXT_PUBLIC_STATIC_WEBSITE_ONLY === "true";

function keyOf(program: PreviewProgram) {
  return `${program.folder} ${program.entry}`;
}

/** Runs a program of the conversation on the server and lets the user use it here. */
export function RunTab() {
  const { t } = useI18n();
  const texts = t.workbench.run;
  const { threadId } = useWorkbench();
  const { thread, isMock } = useThread();
  const queryClient = useQueryClient();
  const [picked, setPicked] = useState<string | null>(null);
  /** The page that was open when the user asked for the newest version. */
  const returnTo = useRef<string | null>(null);
  const live = !isStaticSite && !isMock;
  const { data, isPending, isError, refetch } = useQuery({
    queryKey: previewQueryKey(threadId),
    queryFn: ({ signal }) => loadPreview(threadId, signal),
    enabled: live,
    retry: false,
    refetchOnWindowFocus: false,
  });
  const working = thread.isLoading;
  const wasWorking = useRef(working);
  useEffect(() => {
    // The agent may have written a program meanwhile.
    if (wasWorking.current && !working) void refetch();
    wasWorking.current = working;
  }, [refetch, working]);

  const setRun = useCallback(
    (run: PreviewRun) =>
      queryClient.setQueryData<PreviewStatus>(
        previewQueryKey(threadId),
        (status) =>
          status && {
            ...status,
            run,
            outdated: status.outdated && status.run?.id === run.id,
          },
      ),
    [queryClient, threadId],
  );
  const start = useMutation({
    mutationFn: (program: PreviewProgram) => startPreview(threadId, program),
    onSuccess: setRun,
    onError: () => {
      toast.error(texts.requestFailed);
      void refetch();
    },
  });

  if (!live || (data && !data.lacks && data.programs.length === 0 && !data.run))
    return (
      <Notice
        icon={<PlayIcon />}
        title={texts.nothingTitle}
        description={texts.nothingDescription}
      />
    );
  if (isPending) {
    return (
      <div className="flex flex-col gap-3 p-3">
        <Skeleton className="h-8" />
        <Skeleton className="h-64" />
      </div>
    );
  }
  if (isError) {
    return (
      <Notice icon={<TriangleAlertIcon />} title={texts.requestFailed}>
        <Button size="sm" variant="outline" onClick={() => void refetch()}>
          {texts.retry}
        </Button>
      </Notice>
    );
  }
  if (data.lacks) {
    return (
      <Notice
        icon={<TriangleAlertIcon />}
        title={texts.unavailableTitle}
        description={
          {
            environment: texts.noEnvironment,
            browser: texts.noBrowser,
            files: texts.noLocalFiles,
            workers: texts.severalWorkers,
          }[data.lacks]
        }
      />
    );
  }

  const mine = data.run?.thread_id === threadId ? data.run : null;
  if (mine && mine.state !== "ended") {
    return (
      <RunningProgram
        key={mine.id}
        run={mine}
        returnTo={returnTo}
        outdated={data.outdated && !working}
        restarting={start.isPending}
        onRun={setRun}
        onRestart={(path) => {
          returnTo.current = path;
          start.mutate({ folder: mine.folder, entry: mine.entry });
        }}
        onLost={() => void refetch()}
      />
    );
  }

  const chosen =
    data.programs.find((program) => keyOf(program) === picked) ??
    data.programs.find((program) => mine && keyOf(program) === keyOf(mine)) ??
    data.programs[0];
  const failed = mine?.reason === "start";
  const elsewhere = data.run && !mine && data.run.state !== "ended";
  return (
    <div className="flex size-full min-h-0 flex-col overflow-y-auto">
      <Notice
        icon={failed ? <TriangleAlertIcon /> : <CirclePlayIcon />}
        title={failed ? texts.failedTitle : texts.idleTitle}
        description={
          mine?.reason
            ? mine.reason === "start"
              ? undefined
              : texts.ended[mine.reason]
            : texts.idleDescription
        }
      >
        {chosen ? (
          <>
            {data.programs.length > 1 && (
              <Select value={keyOf(chosen)} onValueChange={setPicked}>
                <SelectTrigger aria-label={texts.program} className="w-full">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  {data.programs.map((program) => (
                    <SelectItem key={keyOf(program)} value={keyOf(program)}>
                      <ProgramName program={program} />
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            )}
            {data.programs.length === 1 && (
              <span className="text-muted-foreground text-xs break-all">
                <ProgramName program={chosen} />
              </span>
            )}
            <Button
              disabled={start.isPending}
              onClick={() => {
                returnTo.current = null;
                start.mutate(chosen);
              }}
            >
              {start.isPending ? (
                <LoaderCircleIcon className="animate-spin" />
              ) : (
                <PlayIcon />
              )}
              {mine ? texts.restart : texts.start}
            </Button>
            {elsewhere && (
              <p className="text-muted-foreground text-xs">
                {texts.otherConversation}
              </p>
            )}
          </>
        ) : (
          <p className="text-muted-foreground text-sm">
            {texts.nothingDescription}
          </p>
        )}
      </Notice>
      {(failed || mine?.reason === "exited" || mine?.reason === "failed") && (
        <OutputPanel key={mine.id} className="mx-4 mb-4 rounded-lg border" />
      )}
    </div>
  );
}

function ProgramName({ program }: { program: PreviewProgram }) {
  return (
    <span>
      {program.folder}
      {program.entry !== "static" && (
        <span className="text-muted-foreground"> · {program.entry}</span>
      )}
    </span>
  );
}

function Notice({
  icon,
  title,
  description,
  children,
}: {
  icon: ReactNode;
  title: string;
  description?: string;
  children?: ReactNode;
}) {
  return (
    <Empty className="min-h-64">
      <EmptyHeader>
        <EmptyMedia variant="icon">{icon}</EmptyMedia>
        <EmptyTitle>{title}</EmptyTitle>
        {description && <EmptyDescription>{description}</EmptyDescription>}
      </EmptyHeader>
      {children && <EmptyContent>{children}</EmptyContent>}
    </Empty>
  );
}

function BarButton({
  label,
  pressed,
  className,
  ...props
}: { label: string; pressed?: boolean } & ComponentProps<typeof Button>) {
  return (
    <Button
      size="icon-sm"
      variant={pressed ? "secondary" : "ghost"}
      aria-label={label}
      aria-pressed={pressed}
      title={label}
      className={cn("shrink-0", className)}
      {...props}
    />
  );
}

function RunningProgram({
  run,
  returnTo,
  outdated,
  restarting,
  onRun,
  onRestart,
  onLost,
}: {
  run: PreviewRun;
  returnTo: { current: string | null };
  outdated: boolean;
  restarting: boolean;
  onRun: (run: PreviewRun) => void;
  onRestart: (path: string) => void;
  onLost: () => void;
}) {
  const { t } = useI18n();
  const texts = t.workbench.run;
  const { threadId } = useWorkbench();
  const screenRef = useRef<RunScreenHandle | null>(null);
  const addressRef = useRef<HTMLInputElement | null>(null);
  const [path, setPath] = useState(run.path);
  /** What the user types into the address, until it is sent. */
  const [typed, setTyped] = useState<string | null>(null);
  const [seen, setSeen] = useState(false);
  const [phone, setPhone] = useState(false);
  const [showLog, setShowLog] = useState(false);
  const [pointing, setPointing] = useState(false);
  const [hovered, setHovered] = useState<PreviewElement | null>(null);
  const [remarkOn, setRemarkOn] = useState<PreviewElement | null>(null);
  const [choices, setChoices] = useState<Choices | null>(null);
  const [question, setQuestion] = useState<Extract<
    PreviewNews,
    { type: "dialog" }
  > | null>(null);

  const { connection, send, reconnect } = usePreviewStream(
    threadId,
    run.id,
    (picture) => {
      screenRef.current?.draw(picture);
      if (!seen) setSeen(true);
    },
    (news) => {
      if (news.type === "state") {
        onRun(news);
        setPath(news.path);
        const before = returnTo.current;
        if (news.state === "running" && before !== null) {
          returnTo.current = null;
          if (before !== news.path) send({ type: "navigate", path: before });
        }
      } else if (news.type === "url") {
        setPath(news.path);
        // What was pointed at may be gone.
        setHovered(null);
        setChoices(null);
      } else if (news.type === "dialog") {
        setQuestion(news.kind ? news : null);
      } else if (news.type === "choices") {
        setChoices(news);
      } else if (news.type === "copied") {
        void navigator.clipboard?.writeText(news.text).catch(() => undefined);
      } else if (news.type === "element") {
        setHovered(news.element);
        if (news.pick && news.element) {
          setPointing(false);
          setRemarkOn(news.element);
        }
      }
    },
  );

  const go = (to: "back" | "forward" | "reload") => send({ type: to });
  const about = remarkOn && describeElement(remarkOn, run);
  const outline = remarkOn ?? (pointing ? hovered : null);
  const ready = run.state === "running" && connection === "open";

  return (
    <div className="flex size-full min-h-0 flex-col">
      <div
        role="toolbar"
        aria-label={texts.screen}
        className="flex shrink-0 items-center gap-1 border-b px-2 py-1.5"
      >
        <BarButton
          label={texts.back}
          disabled={!ready}
          onClick={() => go("back")}
        >
          <ArrowLeftIcon />
        </BarButton>
        <BarButton
          label={texts.forward}
          disabled={!ready}
          className="hidden sm:inline-flex"
          onClick={() => go("forward")}
        >
          <ArrowRightIcon />
        </BarButton>
        <BarButton
          label={texts.reload}
          disabled={!ready}
          onClick={() => go("reload")}
        >
          <RotateCwIcon />
        </BarButton>
        <form
          className="min-w-0 flex-1"
          onSubmit={(event) => {
            event.preventDefault();
            if (typed !== null) send({ type: "navigate", path: typed });
            setTyped(null);
            addressRef.current?.blur();
          }}
        >
          <Input
            ref={addressRef}
            aria-label={texts.address}
            className="h-8"
            spellCheck={false}
            disabled={!ready}
            value={typed ?? path}
            onChange={(event) => setTyped(event.target.value)}
            onBlur={() => setTyped(null)}
            onKeyDown={(event) => {
              if (event.key === "Escape") {
                event.stopPropagation();
                setTyped(null);
              }
            }}
          />
        </form>
        <BarButton
          label={texts.point}
          pressed={pointing}
          disabled={!ready}
          onClick={() => {
            setRemarkOn(null);
            setHovered(null);
            setPointing((value) => !value);
          }}
        >
          <MousePointerClickIcon />
        </BarButton>
        <BarButton
          label={texts.phone}
          pressed={phone}
          disabled={!ready}
          className="hidden sm:inline-flex"
          onClick={() => setPhone((value) => !value)}
        >
          <SmartphoneIcon />
        </BarButton>
        <BarButton
          label={texts.log}
          pressed={showLog}
          onClick={() => setShowLog((value) => !value)}
        >
          <SquareTerminalIcon />
        </BarButton>
        <BarButton
          label={texts.restart}
          disabled={restarting || run.state === "starting"}
          onClick={() => onRestart(path)}
        >
          <RefreshCwIcon className={cn(restarting && "animate-spin")} />
        </BarButton>
        <BarButton
          label={texts.stop}
          onClick={() => void stopPreview(threadId).then(onLost)}
        >
          <SquareIcon />
        </BarButton>
      </div>

      {outdated && ready && (
        <div
          role="status"
          className="flex shrink-0 flex-wrap items-center gap-2 border-b px-3 py-1.5 text-sm"
        >
          <span className="min-w-40 flex-1">{texts.outdated}</span>
          <Button
            size="sm"
            disabled={restarting}
            onClick={() => onRestart(path)}
          >
            {texts.restart}
          </Button>
        </div>
      )}
      <div className="relative flex min-h-0 flex-1 flex-col">
        <RunScreen
          ref={screenRef}
          phone={phone}
          pointing={pointing}
          outline={outline?.rect ?? null}
          choices={choices}
          connected={ready}
          send={send}
          onChosen={() => setChoices(null)}
          onLeave={() => addressRef.current?.focus()}
        />
        {/* Over the page: next to it they would change the size it lays itself out for. */}
        <div className="absolute inset-x-0 top-0">
          {question && (
            <PageQuestion
              key={`${question.kind} ${question.message}`}
              question={question}
              onAnswer={(accept, text) => {
                setQuestion(null);
                send({ type: "dialog", accept, text });
              }}
            />
          )}
          {pointing && (
            <p
              role="status"
              className="bg-muted text-muted-foreground px-3 py-1.5 text-xs"
            >
              {texts.pointHint}
            </p>
          )}
        </div>
        {(!seen || connection !== "open") && (
          <div
            role="status"
            className={cn(
              "text-muted-foreground absolute inset-0 flex flex-col items-center justify-center gap-3 text-sm",
              seen && "bg-background/90 text-foreground",
            )}
          >
            {connection === "lost" ? (
              <>
                {texts.disconnected}
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => {
                    // The run may be gone, for example after a restart of the server.
                    onLost();
                    reconnect();
                  }}
                >
                  {texts.reconnect}
                </Button>
              </>
            ) : (
              <>
                <LoaderCircleIcon className="size-5 animate-spin" />
                {run.state === "starting" ? texts.starting : texts.connecting}
              </>
            )}
          </div>
        )}
        {about && (
          <div className="absolute inset-x-3 bottom-3">
            <RemarkBox
              key={about.quote}
              where={about.where}
              quote={about.quote}
              onClose={() => setRemarkOn(null)}
            />
          </div>
        )}
      </div>
      {showLog && <OutputPanel live className="max-h-[40%] border-t" />}
    </div>
  );
}

/** What the page asks with `alert`, `confirm` or `prompt`. It waits for the answer. */
function PageQuestion({
  question,
  onAnswer,
}: {
  question: Extract<PreviewNews, { type: "dialog" }>;
  onAnswer: (accept: boolean, text?: string) => void;
}) {
  const { t } = useI18n();
  const [text, setText] = useState(question.value ?? "");
  const acceptRef = useRef<HTMLButtonElement | null>(null);
  const isPrompt = question.kind === "prompt";
  useEffect(() => {
    if (!isPrompt) acceptRef.current?.focus();
  }, [isPrompt]);
  return (
    <form
      role="alertdialog"
      aria-label={question.message}
      className="bg-background flex flex-wrap items-center gap-2 border-b px-3 py-2 shadow-sm"
      onSubmit={(event) => {
        event.preventDefault();
        onAnswer(true, isPrompt ? text : undefined);
      }}
    >
      <p className="min-w-40 flex-1 text-sm break-words whitespace-pre-wrap">
        {question.message}
      </p>
      {isPrompt && (
        <Input
          autoFocus
          aria-label={question.message}
          className="h-8 min-w-40 flex-1"
          value={text}
          onChange={(event) => setText(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter" && isIMEComposing(event)) {
              event.preventDefault();
            }
          }}
        />
      )}
      {question.kind !== "alert" && (
        <Button
          type="button"
          size="sm"
          variant="outline"
          onClick={() => onAnswer(false)}
        >
          {t.common.cancel}
        </Button>
      )}
      <Button ref={acceptRef} type="submit" size="sm">
        {t.workbench.run.ok}
      </Button>
    </form>
  );
}

function OutputPanel({
  live = false,
  className,
}: {
  live?: boolean;
  className?: string;
}) {
  const { t } = useI18n();
  const texts = t.workbench.run;
  const { threadId } = useWorkbench();
  const { data, isPending, isError } = useQuery({
    queryKey: [...previewQueryKey(threadId), "output"],
    queryFn: ({ signal }) => loadPreviewOutput(threadId, signal),
    retry: false,
    gcTime: 0,
    refetchInterval: live ? 3000 : false,
  });
  const endRef = useRef<HTMLPreElement | null>(null);
  const lines = [
    data?.log.trimEnd() ?? "",
    ...(data?.errors.length ? [texts.pageErrors, ...data.errors] : []),
  ]
    .filter(Boolean)
    .join("\n");
  useEffect(() => {
    const element = endRef.current;
    if (element) element.scrollTop = element.scrollHeight;
  }, [lines]);
  return (
    <section
      aria-label={texts.log}
      className={cn("flex min-h-0 shrink-0 flex-col", className)}
    >
      <h3 className="text-muted-foreground px-3 pt-2 text-xs font-medium">
        {texts.log}
      </h3>
      <pre
        ref={endRef}
        tabIndex={0}
        className="min-h-0 overflow-auto px-3 py-2 font-mono text-xs break-words whitespace-pre-wrap"
      >
        {isPending ? "…" : isError ? texts.requestFailed : lines || texts.noLog}
      </pre>
    </section>
  );
}
