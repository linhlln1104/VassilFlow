import { expect, test } from "@rstest/core";

import {
  describeElement,
  fitInto,
  previewKey,
} from "@/components/workspace/workbench/preview-input";

const key = (name: string, held: Partial<Record<string, boolean>> = {}) =>
  previewKey({
    key: name,
    ctrlKey: false,
    metaKey: false,
    altKey: false,
    shiftKey: false,
    ...held,
  });

test("keys go to the page, characters and the browser's own shortcuts do not", () => {
  expect(key("Enter")).toEqual({ type: "key", key: "Enter" });
  expect(key("ArrowLeft", { ctrlKey: true, shiftKey: true })).toEqual({
    type: "key",
    key: "Control+Shift+ArrowLeft",
  });
  expect(key("a", { metaKey: true })).toEqual({
    type: "key",
    key: "Control+A",
  });
  expect(key("c", { ctrlKey: true })).toEqual({ type: "copy", cut: false });
  expect(key("X", { ctrlKey: true })).toEqual({ type: "copy", cut: true });
  // Text, also from an input method, comes through the field. Ctrl+V fills it.
  for (const name of ["a", "Process", "Unidentified", "F5"]) {
    expect(key(name)).toBeNull();
  }
  for (const name of ["v", "r", "w"]) {
    expect(key(name, { ctrlKey: true })).toBeNull();
  }
  // AltGr is Ctrl+Alt on Windows and makes characters.
  expect(key("c", { ctrlKey: true, altKey: true })).toBeNull();
});

test("a picture is centred in the panel", () => {
  expect(
    fitInto({ width: 400, height: 400 }, { width: 100, height: 200 }),
  ).toEqual({ left: 100, top: 0, width: 200, height: 400 });
  expect(
    fitInto({ width: 0, height: 0 }, { width: 100, height: 200 }).width,
  ).toBe(0);
});

test("a remark names the element for the user and for the agent", () => {
  const program = { folder: "workspace/shop", entry: "main:app" };
  const element = {
    tag: "button",
    selector: "form > button.save",
    text: "Lưu",
    path: "/new",
    rect: [0, 0, 0, 0] as [number, number, number, number],
  };
  expect(describeElement(element, program)).toEqual({
    where: "“Lưu” (/new)",
    quote:
      "Program: workspace/shop (main:app)\nPage: /new\nElement: form > button.save\nText: Lưu",
  });
  expect(describeElement({ ...element, text: "" }, program).where).toBe(
    "<button> (/new)",
  );
});
