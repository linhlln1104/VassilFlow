import { beforeEach, describe, expect, it, rs } from "@rstest/core";

rs.mock("@/core/api/fetcher", () => ({ fetch: rs.fn() }));
rs.mock("@/core/config", () => ({ getBackendBaseURL: () => "" }));

import { GatewayApiError } from "@/core/api/errors";
import { fetch } from "@/core/api/fetcher";
import {
  fetchWorkItems,
  startWorkItem,
  updateWorkItem,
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
});
