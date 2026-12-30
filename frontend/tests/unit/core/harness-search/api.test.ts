import { beforeEach, describe, expect, it, rs } from "@rstest/core";

rs.mock("@/core/api/fetcher", () => ({ fetch: rs.fn() }));
rs.mock("@/core/config", () => ({ getBackendBaseURL: () => "" }));

import { GatewayApiError } from "@/core/api/errors";
import { fetch } from "@/core/api/fetcher";
import {
  acceptResult,
  deleteExperiment,
  deleteLesson,
  fetchExperiments,
  fetchLessons,
  FilesChangedError,
  startExperiment,
} from "@/core/harness-search/api";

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

describe("harness search api", () => {
  it("deletes one experiment and passes on a refusal", async () => {
    mockedFetch.mockResolvedValueOnce(new Response(null, { status: 204 }));
    await deleteExperiment("hx/1");
    const [url, init] = mockedFetch.mock.calls[0]!;
    expect(url).toBe("/api/harness-search/experiments/hx%2F1");
    expect(init?.method).toBe("DELETE");
    mockedFetch.mockResolvedValueOnce(jsonResponse({ detail: "Busy" }, 409));
    await expect(deleteExperiment("hx")).rejects.toMatchObject({
      status: 409,
      message: "Busy",
    });
  });

  it("posts the start payload unchanged", async () => {
    const payload = {
      source_thread_id: "t1",
      task: "Fix the report",
      k: 2,
      mode: "sequential" as const,
      profile: "reference" as const,
      editor_model: null,
      context: { model_name: "big" },
    };
    mockedFetch.mockResolvedValueOnce(jsonResponse({ experiment_id: "hx" }));
    await startExperiment(payload);
    const [url, init] = mockedFetch.mock.calls[0]!;
    expect(url).toBe("/api/harness-search/experiments");
    expect(init?.method).toBe("POST");
    expect(JSON.parse(init?.body as string)).toEqual(payload);
  });

  it("carries the server's reason when a start is refused", async () => {
    mockedFetch.mockResolvedValueOnce(
      jsonResponse({ detail: "Another experiment is running" }, 409),
    );
    await expect(
      startExperiment({
        source_thread_id: "t1",
        task: "x",
        k: 1,
        mode: "parallel",
        profile: "reference",
        editor_model: null,
        context: {},
      }),
    ).rejects.toMatchObject({
      status: 409,
      message: "Another experiment is running",
    });
  });

  it("names the run it accepts", async () => {
    mockedFetch.mockResolvedValueOnce(jsonResponse({ experiment_id: "hx/1" }));
    await acceptResult("hx/1", "base1");
    const [url, init] = mockedFetch.mock.calls[0]!;
    expect(url).toBe("/api/harness-search/experiments/hx%2F1/accept");
    expect(JSON.parse(init?.body as string)).toEqual({ label: "base1" });
    // A result that is not whole is taken only when the owner said so.
    mockedFetch.mockResolvedValueOnce(jsonResponse({ experiment_id: "hx" }));
    await acceptResult("hx", "base1", true);
    expect(JSON.parse(mockedFetch.mock.calls[1]![1]?.body as string)).toEqual({
      label: "base1",
      allow_incomplete: true,
    });
  });

  it("reports the files that changed in the conversation", async () => {
    mockedFetch.mockResolvedValueOnce(
      jsonResponse(
        {
          detail: {
            code: "files_changed",
            message: "Files changed",
            files: ["workspace/a.py", 3],
          },
        },
        409,
      ),
    );
    const error = await acceptResult("hx", "agg1").catch((e: unknown) => e);
    expect(error).toBeInstanceOf(FilesChangedError);
    expect((error as FilesChangedError).files).toEqual(["workspace/a.py"]);
  });

  it("keeps any other refusal an ordinary error", async () => {
    mockedFetch.mockResolvedValueOnce(
      jsonResponse({ detail: "The conversation has a run in flight" }, 409),
    );
    const error = await acceptResult("hx", "agg1").catch((e: unknown) => e);
    expect(error).toBeInstanceOf(GatewayApiError);
    expect(error).not.toBeInstanceOf(FilesChangedError);
    expect((error as Error).message).toBe(
      "The conversation has a run in flight",
    );
  });

  it("fills in missing lists, filters lessons and removes one", async () => {
    mockedFetch.mockResolvedValueOnce(jsonResponse({}));
    await expect(fetchExperiments()).resolves.toEqual({
      experiments: [],
      busy: false,
    });
    mockedFetch.mockResolvedValueOnce(jsonResponse({}));
    await expect(fetchLessons("p 1")).resolves.toEqual([]);
    expect(mockedFetch.mock.calls[1]![0]).toBe(
      "/api/harness-search/lessons?project_id=p+1",
    );
    mockedFetch.mockResolvedValueOnce(new Response(null, { status: 204 }));
    await expect(deleteLesson("hl_1")).resolves.toBeUndefined();
    expect(mockedFetch.mock.calls[2]![1]?.method).toBe("DELETE");
  });
});
