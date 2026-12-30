import { beforeEach, describe, expect, it, rs } from "@rstest/core";

rs.mock("@/core/api/fetcher", () => ({ fetch: rs.fn() }));
rs.mock("@/core/config", () => ({ getBackendBaseURL: () => "" }));

import { GatewayApiError } from "@/core/api/errors";
import { fetch } from "@/core/api/fetcher";
import {
  acceptWorkItem,
  declineWorkItem,
  fetchWorkItems,
  redoWorkItem,
  runWorkChecks,
  startWorkItem,
  takeWorkPart,
  updateWorkItem,
  WorkFilesChangedError,
} from "@/core/work-board/api";

const mockedFetch = rs.mocked(fetch);

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

beforeEach(() => {
  mockedFetch.mockReset();
});

describe("work board api", () => {
  it("lists items for a project and fills in missing fields", async () => {
    mockedFetch.mockResolvedValueOnce(jsonResponse({}));
    await expect(fetchWorkItems("p 1")).resolves.toEqual({
      items: [],
      agents_working: 0,
    });
    expect(mockedFetch).toHaveBeenCalledWith("/api/work/items?project_id=p+1");
  });

  it("sends a status move as a PATCH", async () => {
    mockedFetch.mockResolvedValueOnce(jsonResponse({ id: "a" }));
    await updateWorkItem("a/b", { status: "done", position: 3 });
    const [url, init] = mockedFetch.mock.calls[0]!;
    expect(url).toBe("/api/work/items/a%2Fb");
    expect(init).toMatchObject({ method: "PATCH" });
    expect(JSON.parse(init?.body as string)).toEqual({
      status: "done",
      position: 3,
    });
  });

  it("surfaces the server's detail on a refusal", async () => {
    mockedFetch.mockResolvedValueOnce(
      jsonResponse({ detail: "This item is already running" }, 409),
    );
    const error = await startWorkItem("a").catch((e: unknown) => e);
    expect(error).toBeInstanceOf(GatewayApiError);
    expect((error as GatewayApiError).status).toBe(409);
    expect((error as GatewayApiError).message).toBe(
      "This item is already running",
    );
  });

  it("sends a start with a body only when it also sets the acceptance", async () => {
    mockedFetch.mockImplementation(async () => jsonResponse({ id: "a" }));
    await startWorkItem("a");
    await startWorkItem("a", { acceptance: false });
    expect(mockedFetch.mock.calls).toEqual([
      ["/api/work/items/a/start", { method: "POST" }],
      [
        "/api/work/items/a/start",
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: '{"acceptance":false}',
        },
      ],
    ]);
  });

  it("sends the user's decisions", async () => {
    mockedFetch.mockImplementation(async () => jsonResponse({ id: "a" }));
    await acceptWorkItem("a", { keepBoth: true });
    await redoWorkItem("a", "Shorter, please");
    await declineWorkItem("a");
    await takeWorkPart("a/b");
    await runWorkChecks("a/b");
    expect(
      mockedFetch.mock.calls.map(([url, init]) => [
        url,
        init?.method,
        init?.body ? JSON.parse(init.body as string) : null,
      ]),
    ).toEqual([
      ["/api/work/items/a/accept", "POST", { keep_both: true }],
      ["/api/work/items/a/redo", "POST", { notes: "Shorter, please" }],
      ["/api/work/items/a/decline", "POST", null],
      ["/api/work/items/a%2Fb/take", "POST", null],
      ["/api/work/items/a%2Fb/checks", "POST", null],
    ]);
  });

  it("names the files that changed in the chat", async () => {
    mockedFetch.mockResolvedValueOnce(
      jsonResponse(
        {
          detail: {
            code: "files_changed",
            message: "The chat changed the same files",
            files: ["workspace/app.py"],
          },
        },
        409,
      ),
    );
    const error = await acceptWorkItem("a").catch((e: unknown) => e);
    expect(error).toBeInstanceOf(WorkFilesChangedError);
    expect((error as WorkFilesChangedError).files).toEqual([
      "workspace/app.py",
    ]);
  });

  it("keeps the server's words for every other refused result", async () => {
    mockedFetch.mockResolvedValueOnce(
      jsonResponse({ detail: "The chat is busy" }, 409),
    );
    const error = await acceptWorkItem("a").catch((e: unknown) => e);
    expect(error).not.toBeInstanceOf(WorkFilesChangedError);
    expect((error as Error).message).toBe("The chat is busy");
  });
});
