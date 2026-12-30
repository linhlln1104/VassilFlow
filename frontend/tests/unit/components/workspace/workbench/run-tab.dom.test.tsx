import { afterEach, beforeEach, expect, rs, test } from "@rstest/core";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  act,
  cleanup,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";

import { RunTab } from "@/components/workspace/workbench/run-tab";
import { I18nProvider } from "@/core/i18n/context";

const added = rs.hoisted(() => [] as { label: string; content: string }[]);
const chat = rs.hoisted(() => ({ text: "" }));

rs.mock("@/components/workspace/workbench/context", () => ({
  useWorkbench: () => ({ threadId: "t" }),
}));
rs.mock("@/components/workspace/messages/context", () => ({
  useThread: () => ({ thread: { isLoading: false }, isMock: false }),
}));
rs.mock("@/components/workspace/sidecar/context", () => ({
  useMaybeSidecar: () => ({
    addContextToConversation: (context: { label: string; content: string }) =>
      added.push(context),
  }),
}));
rs.mock("@/components/ai-elements/prompt-input", () => ({
  usePromptInputController: () => ({
    textInput: {
      value: chat.text,
      setInput: (value: string) => (chat.text = value),
    },
  }),
}));

const RUN = {
  id: "r1",
  thread_id: "t",
  folder: "workspace/shop",
  entry: "main:app",
  state: "starting",
  reason: null,
  path: "/",
  title: "",
};
const shop = { folder: "workspace/shop", entry: "main:app" };

let status: Record<string, unknown>;
let requests: string[];
let sockets: FakeSocket[];

class FakeSocket {
  static OPEN = 1;
  readyState = 0;
  sent: Record<string, unknown>[] = [];
  onopen?: () => void;
  onclose?: () => void;
  onmessage?: (message: { data: string }) => void;
  constructor(readonly url: string) {
    sockets.push(this);
  }
  send(data: string) {
    this.sent.push(JSON.parse(data) as Record<string, unknown>);
  }
  close() {
    this.readyState = 3;
  }
  open() {
    this.readyState = 1;
    act(() => this.onopen?.());
  }
  news(message: Record<string, unknown>) {
    act(() => this.onmessage?.({ data: JSON.stringify(message) }));
  }
}

beforeEach(() => {
  status = {
    lacks: null,
    programs: [shop],
    run: null,
    outdated: false,
  };
  requests = [];
  sockets = [];
  added.length = 0;
  chat.text = "Also:";
  rs.stubGlobal("WebSocket", FakeSocket);
  rs.stubGlobal("fetch", (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(
      input instanceof Request ? input.url : String(input),
      "http://localhost",
    ).pathname;
    const method = init?.method ?? "GET";
    requests.push(
      `${method} ${url}${typeof init?.body === "string" ? ` ${init.body}` : ""}`,
    );
    if (method === "DELETE") {
      status = {
        ...status,
        run: { ...RUN, state: "ended", reason: "stopped" },
      };
      return Promise.resolve(new Response(null, { status: 204 }));
    }
    const body =
      method === "POST"
        ? RUN
        : url.endsWith("/output")
          ? { log: "NameError: x", errors: ["TypeError: y"] }
          : status;
    return Promise.resolve(Response.json(body));
  });
});
afterEach(() => {
  cleanup();
  rs.unstubAllGlobals();
});

function show() {
  return render(
    <QueryClientProvider client={new QueryClient()}>
      <I18nProvider initialLocale="en-US">
        <RunTab />
      </I18nProvider>
    </QueryClientProvider>,
  );
}

async function running() {
  show();
  fireEvent.click(await screen.findByRole("button", { name: "Run" }));
  await waitFor(() => expect(sockets).toHaveLength(1));
  const socket = sockets[0]!;
  socket.open();
  socket.news({ type: "state", ...RUN, state: "running" });
  await waitFor(() =>
    expect(
      screen.getByRole<HTMLButtonElement>("button", { name: "Back" }).disabled,
    ).toBe(false),
  );
  return socket;
}

test("starts the program that was found and follows its page", async () => {
  const socket = await running();
  expect(requests).toContain(
    `POST /api/threads/t/preview ${JSON.stringify(shop)}`,
  );
  expect(socket.url).toMatch(
    /^ws.*\/api\/threads\/t\/preview\/stream\?run=r1$/,
  );

  socket.news({ type: "url", path: "/orders", title: "Orders" });
  const address = screen.getByLabelText<HTMLInputElement>(
    "Address in the program",
  );
  expect(address.value).toBe("/orders");
  fireEvent.change(address, { target: { value: "/new" } });
  fireEvent.submit(address.form!);
  fireEvent.click(screen.getByRole("button", { name: "Back" }));

  const keys = screen.getByLabelText<HTMLTextAreaElement>(
    /^Page of the program\./,
  );
  fireEvent.input(keys, { target: { value: "ế" } });
  expect(keys.value).toBe("");
  fireEvent.keyDown(keys, { key: "Enter" });
  expect(socket.sent).toEqual([
    { type: "navigate", path: "/new" },
    { type: "back" },
    { type: "text", text: "ế" },
    { type: "key", key: "Enter" },
  ]);
  fireEvent.keyDown(keys, { key: "F6" });
  expect(document.activeElement).toBe(address);
});

test("a question of the page waits for the user", async () => {
  const socket = await running();
  socket.news({ type: "dialog", kind: "prompt", message: "Name?", value: "A" });
  fireEvent.change(screen.getByLabelText("Name?", { selector: "input" }), {
    target: { value: "B" },
  });
  fireEvent.click(screen.getByRole("button", { name: "OK" }));
  expect(socket.sent).toEqual([{ type: "dialog", accept: true, text: "B" }]);
  expect(screen.queryByRole("alertdialog")).toBeNull();
});

test("a remark on an element goes to the chat box", async () => {
  const socket = await running();
  fireEvent.click(
    screen.getByRole("button", { name: "Point at something to change" }),
  );
  socket.news({
    type: "element",
    pick: true,
    element: {
      tag: "button",
      selector: "button#b",
      text: "Save",
      path: "/",
      rect: [0, 0, 0.1, 0.1],
    },
  });
  fireEvent.change(screen.getByPlaceholderText("What should change here?"), {
    target: { value: "make it green" },
  });
  fireEvent.click(screen.getByRole("button", { name: "Add to chat" }));
  expect(added).toHaveLength(1);
  expect(added[0]!.content).toContain("Element: button#b");
  expect(chat.text).toBe("Also:\n“Save” (/): make it green");
});

test("says that the page is older than the files", async () => {
  status = {
    ...status,
    run: { ...RUN, id: "old", state: "running" },
    outdated: true,
  };
  show();
  await waitFor(() => expect(sockets).toHaveLength(1));
  sockets[0]!.open();
  await screen.findByText(/still shows the old version/);
  const [, notice] = screen.getAllByRole("button", {
    name: "Run the newest version",
  });
  fireEvent.click(notice!);
  await waitFor(() => expect(sockets).toHaveLength(2));
  sockets[1]!.open();
  sockets[1]!.news({ type: "state", ...RUN, state: "running" });
  expect(screen.queryByText(/still shows the old version/)).toBeNull();
});

test("says why a program did not start, with its output", async () => {
  const socket = await running();
  socket.news({ type: "state", ...RUN, state: "ended", reason: "start" });
  expect(await screen.findByText("The program did not start")).toBeTruthy();
  expect(await screen.findByText(/NameError: x/)).toBeTruthy();
  expect(
    screen.getByRole("button", { name: "Run the newest version" }),
  ).toBeTruthy();
});

test("stops, and names what the server lacks", async () => {
  await running();
  fireEvent.click(screen.getByRole("button", { name: "Stop" }));
  expect(await screen.findByText("The run was stopped.")).toBeTruthy();
  cleanup();
  status = { lacks: "browser", programs: [], run: null };
  show();
  expect(await screen.findByText(/project_checks\.browser/)).toBeTruthy();
});
