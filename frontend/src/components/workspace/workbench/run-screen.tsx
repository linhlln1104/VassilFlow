"use client";

import {
  type PointerEvent as ReactPointerEvent,
  type RefObject,
  useEffect,
  useImperativeHandle,
  useRef,
  useState,
} from "react";

import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { useI18n } from "@/core/i18n/hooks";
import { cn } from "@/lib/utils";

import {
  type Box,
  fitInto,
  type PartRect,
  type PreviewInput,
  previewKey,
} from "./preview-input";

const PHONE = { width: 390, height: 844 };
const TOUCH_SLOP = 8;

export interface RunScreenHandle {
  draw: (picture: Blob) => void;
}

export interface Choices {
  options: { label: string; disabled: boolean }[];
  selected: number;
  rect: PartRect;
}

function placed(picture: Box, rect: PartRect) {
  return {
    left: picture.left + rect[0] * picture.width,
    top: picture.top + rect[1] * picture.height,
    width: rect[2] * picture.width,
    height: rect[3] * picture.height,
  };
}

/**
 * The program's page as a picture that takes the user's mouse and keyboard.
 *
 * Nothing of the page itself is here, only what it looks like.
 */
export function RunScreen({
  ref,
  phone,
  pointing,
  outline,
  choices,
  connected,
  send,
  onChosen,
  onLeave,
}: {
  ref: RefObject<RunScreenHandle | null>;
  phone: boolean;
  /** The next click says which element the user means. */
  pointing: boolean;
  outline: PartRect | null;
  choices: Choices | null;
  connected: boolean;
  send: (input: PreviewInput) => void;
  onChosen: () => void;
  /** The user wants the keyboard back. */
  onLeave: () => void;
}) {
  const { t } = useI18n();
  const stageRef = useRef<HTMLDivElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const keysRef = useRef<HTMLTextAreaElement | null>(null);
  const [stage, setStage] = useState({ width: 0, height: 0 });
  const [picture, setPicture] = useState({ width: 0, height: 0 });
  const box = fitInto(stage, picture);

  // Only the newest picture counts, however long the ones before it take.
  const drawingRef = useRef<{ busy: boolean; next: Blob | null }>({
    busy: false,
    next: null,
  });
  useImperativeHandle(ref, () => {
    const draw = async (blob: Blob): Promise<void> => {
      const drawing = drawingRef.current;
      if (drawing.busy) {
        drawing.next = blob;
        return;
      }
      drawing.busy = true;
      try {
        const image = await createImageBitmap(blob);
        const canvas = canvasRef.current;
        if (canvas) {
          if (canvas.width !== image.width || canvas.height !== image.height) {
            canvas.width = image.width;
            canvas.height = image.height;
            setPicture({ width: image.width, height: image.height });
          }
          canvas.getContext("2d")?.drawImage(image, 0, 0);
        }
        image.close();
      } catch {
        // A picture that cannot be read is replaced by the next one.
      }
      drawing.busy = false;
      const next = drawing.next;
      drawing.next = null;
      if (next) void draw(next);
    };
    return { draw: (blob) => void draw(blob) };
  }, []);

  useEffect(() => {
    const element = stageRef.current;
    if (!element) return;
    const observer = new ResizeObserver(() =>
      setStage({ width: element.clientWidth, height: element.clientHeight }),
    );
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  // The page gets the size of the panel, so that it lays itself out for it.
  useEffect(() => {
    if (!connected || !stage.width || !stage.height) return;
    const size = phone ? PHONE : stage;
    const timer = window.setTimeout(
      () =>
        send({
          type: "size",
          width: Math.round(size.width),
          height: Math.round(size.height),
        }),
      150,
    );
    return () => window.clearTimeout(timer);
  }, [connected, phone, send, stage]);

  const at = (
    event: { clientX: number; clientY: number },
    /** A drag goes on beside the page, along its edge. */
    held = false,
  ) => {
    const rect = stageRef.current?.getBoundingClientRect();
    if (!rect || !box.width || !box.height) return null;
    const nx = (event.clientX - rect.left - box.left) / box.width;
    const ny = (event.clientY - rect.top - box.top) / box.height;
    if (held) {
      return {
        nx: Math.min(1, Math.max(0, nx)),
        ny: Math.min(1, Math.max(0, ny)),
      };
    }
    return nx >= 0 && nx <= 1 && ny >= 0 && ny <= 1 ? { nx, ny } : null;
  };

  // React listens for the wheel in a way that cannot keep the chat from scrolling.
  const wheelRef = useRef<(event: WheelEvent) => void>(() => undefined);
  wheelRef.current = (event) => {
    event.preventDefault();
    const point = at(event);
    if (!point) return;
    const unit = event.deltaMode === WheelEvent.DOM_DELTA_LINE ? 40 : 1;
    send({
      type: "wheel",
      ...point,
      dx: event.deltaX * unit,
      dy: event.deltaY * unit,
    });
  };
  useEffect(() => {
    const element = stageRef.current;
    const listener = (event: WheelEvent) => wheelRef.current(event);
    element?.addEventListener("wheel", listener, { passive: false });
    return () => element?.removeEventListener("wheel", listener);
  }, []);

  const touchRef = useRef<{ x: number; y: number; moved: boolean } | null>(
    null,
  );
  const pressedRef = useRef<{ button: number; clicks: number } | null>(null);
  const lastPressRef = useRef({ time: 0, x: 0, y: 0, clicks: 0 });

  const press = (event: ReactPointerEvent) => {
    keysRef.current?.focus({ preventScroll: true });
    const point = at(event);
    if (!point) return;
    if (pointing) {
      send({ type: "point", ...point, pick: true });
      return;
    }
    if (event.pointerType === "touch") {
      touchRef.current = { x: event.clientX, y: event.clientY, moved: false };
      return;
    }
    if (event.button !== 0 && event.button !== 2) return;
    const last = lastPressRef.current;
    const again =
      event.timeStamp - last.time < 400 &&
      Math.hypot(event.clientX - last.x, event.clientY - last.y) < 5;
    const clicks = again ? Math.min(3, last.clicks + 1) : 1;
    lastPressRef.current = {
      time: event.timeStamp,
      x: event.clientX,
      y: event.clientY,
      clicks,
    };
    pressedRef.current = { button: event.button, clicks };
    event.currentTarget.setPointerCapture(event.pointerId);
    send({ type: "down", ...point, ...pressedRef.current });
  };

  const move = (event: ReactPointerEvent) => {
    const point = at(event, pressedRef.current !== null);
    if (!point) return;
    if (pointing) {
      send({ type: "point", ...point, pick: false });
      return;
    }
    const touch = touchRef.current;
    if (!touch) {
      if (event.pointerType !== "touch") send({ type: "move", ...point });
      return;
    }
    const dx = touch.x - event.clientX;
    const dy = touch.y - event.clientY;
    if (!touch.moved && Math.hypot(dx, dy) < TOUCH_SLOP) return;
    touchRef.current = { x: event.clientX, y: event.clientY, moved: true };
    // A finger moves the page itself, at the scale it is shown in.
    const scale = picture.width / box.width;
    send({ type: "wheel", ...point, dx: dx * scale, dy: dy * scale });
  };

  const release = (event: ReactPointerEvent) => {
    const point = at(event, pressedRef.current !== null);
    const touch = touchRef.current;
    touchRef.current = null;
    if (touch) {
      if (touch.moved || !point || event.type === "pointercancel") return;
      send({ type: "down", ...point, button: 0, clicks: 1 });
      send({ type: "up", ...point, button: 0, clicks: 1 });
      return;
    }
    const pressed = pressedRef.current;
    pressedRef.current = null;
    if (pressed && point) send({ type: "up", ...point, ...pressed });
  };

  const takeText = (field: HTMLTextAreaElement) => {
    const text = field.value;
    field.value = "";
    if (text) send({ type: "text", text });
  };

  return (
    <div
      ref={stageRef}
      data-testid="run-screen"
      className={cn(
        "bg-muted/40 focus-within:ring-ring relative min-h-0 flex-1 touch-none overflow-hidden outline-none select-none focus-within:ring-2 focus-within:ring-inset",
        pointing && "cursor-crosshair",
      )}
      onPointerDown={press}
      onPointerMove={move}
      onPointerUp={release}
      onPointerCancel={release}
      // Keeps the focus in the field below.
      onMouseDown={(event) => event.preventDefault()}
      onContextMenu={(event) => event.preventDefault()}
    >
      <textarea
        ref={keysRef}
        aria-label={`${t.workbench.run.screen}. ${t.workbench.run.leaveHint}`}
        autoCapitalize="off"
        autoComplete="off"
        autoCorrect="off"
        spellCheck={false}
        className="pointer-events-none absolute top-0 left-0 size-px resize-none opacity-0"
        onKeyDown={(event) => {
          if (event.nativeEvent.isComposing) return;
          if (event.key === "F6") {
            event.preventDefault();
            onLeave();
            return;
          }
          const input = previewKey(event);
          if (!input) return;
          event.preventDefault();
          event.stopPropagation();
          takeText(event.currentTarget);
          send(input);
        }}
        onInput={(event) => {
          if (!event.nativeEvent.isComposing) {
            takeText(event.currentTarget);
          }
        }}
        onCompositionEnd={(event) => takeText(event.currentTarget)}
      />
      <canvas
        ref={canvasRef}
        aria-hidden
        className="absolute"
        style={{ ...box, visibility: box.width ? "visible" : "hidden" }}
      />
      {outline && box.width > 0 && (
        <div
          aria-hidden
          data-testid="run-outline"
          className="border-ring bg-ring/15 pointer-events-none absolute rounded-sm border-2"
          style={placed(box, outline)}
        />
      )}
      {choices && (
        <DropdownMenu
          open
          modal={false}
          onOpenChange={(open) => {
            if (open) return;
            onChosen();
          }}
        >
          <DropdownMenuTrigger asChild>
            <span
              aria-hidden
              className="pointer-events-none absolute"
              style={placed(box, choices.rect)}
            />
          </DropdownMenuTrigger>
          <DropdownMenuContent
            align="start"
            className="max-h-72 min-w-(--radix-dropdown-menu-trigger-width)"
            onCloseAutoFocus={(event) => {
              event.preventDefault();
              keysRef.current?.focus({ preventScroll: true });
            }}
            // The page below must not take these as its own.
            onPointerDown={(event) => event.stopPropagation()}
            onPointerMove={(event) => event.stopPropagation()}
            onPointerUp={(event) => event.stopPropagation()}
          >
            {choices.options.map((option, index) => (
              <DropdownMenuItem
                key={index}
                disabled={option.disabled}
                className={cn(index === choices.selected && "font-medium")}
                onSelect={() => send({ type: "choose", index })}
              >
                {option.label || "\u00a0"}
              </DropdownMenuItem>
            ))}
          </DropdownMenuContent>
        </DropdownMenu>
      )}
    </div>
  );
}
