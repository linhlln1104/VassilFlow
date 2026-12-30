/** Left, top, width and height as parts of the picture's size. */
export type PartRect = [number, number, number, number];

export interface PreviewElement {
  tag: string;
  selector: string;
  text: string;
  path: string;
  rect: PartRect;
}

export type PreviewInput =
  | { type: "move"; nx: number; ny: number }
  | {
      type: "down" | "up";
      nx: number;
      ny: number;
      button: number;
      clicks: number;
    }
  | { type: "wheel"; nx: number; ny: number; dx: number; dy: number }
  | { type: "text"; text: string }
  | { type: "key"; key: string }
  | { type: "copy"; cut: boolean }
  | { type: "choose"; index: number }
  | { type: "dialog"; accept: boolean; text?: string }
  | { type: "point"; nx: number; ny: number; pick: boolean }
  | { type: "size"; width: number; height: number }
  | { type: "navigate"; path: string }
  | { type: "reload" | "back" | "forward" };

const NAMED_KEYS = new Set([
  "Enter",
  "Backspace",
  "Delete",
  "Tab",
  "Escape",
  "ArrowUp",
  "ArrowDown",
  "ArrowLeft",
  "ArrowRight",
  "Home",
  "End",
  "PageUp",
  "PageDown",
]);
/** With Ctrl or Cmd. The others stay with the user's own browser. */
const LETTERS = new Set(["a", "z", "y"]);

/**
 * What a pressed key means for the page, or null when it is not a key press.
 *
 * Characters come as text from the field that has the focus. That way an input
 * method, such as one for Vietnamese, works like in any other field.
 */
export function previewKey(event: {
  key: string;
  ctrlKey: boolean;
  metaKey: boolean;
  altKey: boolean;
  shiftKey: boolean;
}): PreviewInput | null {
  const command = (event.ctrlKey || event.metaKey) && !event.altKey;
  const key = event.key.length === 1 ? event.key.toLowerCase() : event.key;
  if (command && (key === "c" || key === "x")) {
    return { type: "copy", cut: key === "x" };
  }
  if (!NAMED_KEYS.has(key) && !(command && LETTERS.has(key))) return null;
  const held = [
    command ? "Control" : null,
    event.altKey ? "Alt" : null,
    event.shiftKey ? "Shift" : null,
  ].filter((name) => name !== null);
  return {
    type: "key",
    key: [...held, key.length === 1 ? key.toUpperCase() : key].join("+"),
  };
}

export interface Box {
  left: number;
  top: number;
  width: number;
  height: number;
}

/** Where a picture lies that is made to fit into a stage and centred there. */
export function fitInto(
  stage: { width: number; height: number },
  picture: { width: number; height: number },
): Box {
  if (!picture.width || !picture.height || !stage.width || !stage.height) {
    return { left: 0, top: 0, width: 0, height: 0 };
  }
  const scale = Math.min(
    stage.width / picture.width,
    stage.height / picture.height,
  );
  const width = picture.width * scale;
  const height = picture.height * scale;
  return {
    left: (stage.width - width) / 2,
    top: (stage.height - height) / 2,
    width,
    height,
  };
}

/** What a remark on an element is about, for the user and for the agent. */
export function describeElement(
  element: PreviewElement,
  program: { folder: string; entry: string },
): { where: string; quote: string } {
  const name = element.text
    ? `“${element.text.length > 60 ? `${element.text.slice(0, 60)}…` : element.text}”`
    : `<${element.tag}>`;
  return {
    where: `${name} (${element.path})`,
    quote: [
      `Program: ${program.folder} (${program.entry})`,
      `Page: ${element.path}`,
      `Element: ${element.selector}`,
      ...(element.text ? [`Text: ${element.text}`] : []),
    ].join("\n"),
  };
}
