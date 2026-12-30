import type { Message } from "@langchain/langgraph-sdk";
import { afterEach, beforeEach, expect, it, rs } from "@rstest/core";
import { cleanup, render } from "@testing-library/react";

import { MessageGroup } from "@/components/workspace/messages/message-group";
import { buildWriteFileArtifactURL } from "@/core/artifacts/utils";
import { I18nContext } from "@/core/i18n/context";
import { enUS } from "@/core/i18n/locales/en-US";

const { select, setOpen, state } = rs.hoisted(() => ({
  select: rs.fn(),
  setOpen: rs.fn(),
  state: { selectedArtifact: null as string | null, mobile: false },
}));

rs.mock("@/components/workspace/artifacts", () => ({
  useArtifacts: () => ({
    artifacts: [],
    autoOpen: true,
    autoSelect: true,
    selectedArtifact: state.selectedArtifact,
    select,
    setOpen,
  }),
}));
rs.mock("@/hooks/use-mobile", () => ({ useIsMobile: () => state.mobile }));

const path = "/mnt/user-data/outputs/prices.csv";

function run(name: "write_file" | "str_replace") {
  const messages = [
    {
      id: "m",
      type: "ai",
      content: "",
      tool_calls: [{ id: "c", name, args: { path }, type: "tool_call" }],
    },
  ] as Message[];
  render(
    <I18nContext.Provider
      value={{ locale: "en-US", setLocale: () => undefined, t: enUS }}
    >
      <MessageGroup messages={messages} isLoading />
    </I18nContext.Provider>,
  );
  rs.advanceTimersByTime(200);
}

beforeEach(() => {
  rs.useFakeTimers();
  select.mockClear();
  Object.assign(state, { selectedArtifact: null, mobile: false });
});
afterEach(() => {
  cleanup();
  rs.useRealTimers();
});

it("opens the panel for a new file, but not for an edit that has nothing to show", () => {
  run("write_file");
  expect(select).toHaveBeenCalledTimes(1);
  cleanup();
  select.mockClear();
  run("str_replace");
  expect(select).not.toHaveBeenCalled();
});

it("follows an edit of the file that the panel already shows", () => {
  state.selectedArtifact = buildWriteFileArtifactURL({
    filepath: path,
    messageId: "before",
    toolCallId: "before",
  });
  run("str_replace");
  expect(select).toHaveBeenCalledTimes(1);
});

it("never covers the chat on a phone", () => {
  state.mobile = true;
  run("write_file");
  expect(select).not.toHaveBeenCalled();
});
