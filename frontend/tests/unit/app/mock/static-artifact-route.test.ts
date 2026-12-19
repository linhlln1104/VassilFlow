import { readFileSync } from "node:fs";
import path from "node:path";

import { afterEach, describe, expect, it, rs } from "@rstest/core";
import { NextRequest } from "next/server";

import { GET } from "@/app/mock/api/threads/[thread_id]/artifacts/[[...artifact_path]]/route";
import { POST as postHistory } from "@/app/mock/api/threads/[thread_id]/history/route";
import { POST as postSearch } from "@/app/mock/api/threads/search/route";
import { parseByteRangeHeader } from "@/app/mock/api/threads/static-demo-fs";
import { DEMO_THREAD_IDS } from "@/core/threads/static-demo";

const TEXT_DEMO_THREAD_ID = "vf-demo-orchestrator-run";
const DOWNLOAD_DEMO_THREAD_ID = "vf-demo-artifact-builder";

describe("static artifact mock route", () => {
  afterEach(() => {
    rs.restoreAllMocks();
  });

  it("streams a manifest-owned artifact from disk without self-fetch even on https origins", async () => {
    const fetchMock = rs.spyOn(globalThis, "fetch");
    const request = new NextRequest(
      `https://localhost:3000/mock/api/threads/${TEXT_DEMO_THREAD_ID}/artifacts/mnt/user-data/outputs/orchestrator-runbook.md`,
    );
    const expectedBytes = readFileSync(
      path.resolve(
        process.cwd(),
        "public",
        "demo",
        "threads",
        TEXT_DEMO_THREAD_ID,
        "user-data",
        "outputs",
        "orchestrator-runbook.md",
      ),
    );

    const response = await GET(request, {
      params: Promise.resolve({
        thread_id: TEXT_DEMO_THREAD_ID,
        artifact_path: [
          "mnt",
          "user-data",
          "outputs",
          "orchestrator-runbook.md",
        ],
      }),
    });

    expect(fetchMock).not.toHaveBeenCalled();
    expect(response.status).toBe(200);
    expect(response.headers.get("Accept-Ranges")).toBe("bytes");
    expect(response.headers.get("Content-Type")).toBe(
      "text/markdown; charset=utf-8",
    );
    expect(response.headers.get("Content-Length")).toBe(
      String(expectedBytes.byteLength),
    );
    expect(Buffer.from(await response.arrayBuffer())).toEqual(expectedBytes);
  });

  it("supports download disposition headers for artifacts without self-fetch", async () => {
    const fetchMock = rs.spyOn(globalThis, "fetch");
    const request = new NextRequest(
      `https://localhost:3000/mock/api/threads/${DOWNLOAD_DEMO_THREAD_ID}/artifacts/mnt/user-data/outputs/artifact-manifest.json?download=true`,
    );

    const response = await GET(request, {
      params: Promise.resolve({
        thread_id: DOWNLOAD_DEMO_THREAD_ID,
        artifact_path: [
          "mnt",
          "user-data",
          "outputs",
          "artifact-manifest.json",
        ],
      }),
    });

    expect(fetchMock).not.toHaveBeenCalled();
    expect(response.status).toBe(200);
    expect(response.headers.get("Content-Type")).toBe(
      "application/json; charset=utf-8",
    );
    expect(response.headers.get("Content-Disposition")).toBe(
      'attachment; filename="artifact-manifest.json"',
    );
    const bytes = await response.arrayBuffer();
    expect(bytes.byteLength).toBeGreaterThan(0);
  });

  it("preserves bounded range, If-Range, and 416 semantics directly from disk", async () => {
    const fetchMock = rs.spyOn(globalThis, "fetch");
    const expectedBytes = readFileSync(
      path.resolve(
        process.cwd(),
        "public",
        "demo",
        "threads",
        TEXT_DEMO_THREAD_ID,
        "user-data",
        "outputs",
        "orchestrator-runbook.md",
      ),
    );
    const rangeRequest = new NextRequest(
      `https://localhost:3000/mock/api/threads/${TEXT_DEMO_THREAD_ID}/artifacts/mnt/user-data/outputs/orchestrator-runbook.md`,
      { headers: { Range: "bytes=0-31" } },
    );

    const partialResponse = await GET(rangeRequest, {
      params: Promise.resolve({
        thread_id: TEXT_DEMO_THREAD_ID,
        artifact_path: [
          "mnt",
          "user-data",
          "outputs",
          "orchestrator-runbook.md",
        ],
      }),
    });

    expect(fetchMock).not.toHaveBeenCalled();
    expect(partialResponse.status).toBe(206);
    expect(partialResponse.headers.get("Accept-Ranges")).toBe("bytes");
    expect(partialResponse.headers.get("Content-Length")).toBe("32");
    expect(partialResponse.headers.get("Content-Range")).toBe(
      `bytes 0-31/${expectedBytes.byteLength}`,
    );
    expect(Buffer.from(await partialResponse.arrayBuffer())).toEqual(
      expectedBytes.subarray(0, 32),
    );

    const etag = partialResponse.headers.get("ETag");
    expect(etag).toBeTruthy();

    const matchedIfRangeResponse = await GET(
      new NextRequest(
        `https://localhost:3000/mock/api/threads/${TEXT_DEMO_THREAD_ID}/artifacts/mnt/user-data/outputs/orchestrator-runbook.md`,
        { headers: { Range: "bytes=0-15", "If-Range": etag! } },
      ),
      {
        params: Promise.resolve({
          thread_id: TEXT_DEMO_THREAD_ID,
          artifact_path: [
            "mnt",
            "user-data",
            "outputs",
            "orchestrator-runbook.md",
          ],
        }),
      },
    );
    expect(matchedIfRangeResponse.status).toBe(206);
    expect((await matchedIfRangeResponse.arrayBuffer()).byteLength).toBe(16);

    const mismatchedIfRangeResponse = await GET(
      new NextRequest(
        `https://localhost:3000/mock/api/threads/${TEXT_DEMO_THREAD_ID}/artifacts/mnt/user-data/outputs/orchestrator-runbook.md`,
        { headers: { Range: "bytes=0-15", "If-Range": '"stale-etag"' } },
      ),
      {
        params: Promise.resolve({
          thread_id: TEXT_DEMO_THREAD_ID,
          artifact_path: [
            "mnt",
            "user-data",
            "outputs",
            "orchestrator-runbook.md",
          ],
        }),
      },
    );
    expect(mismatchedIfRangeResponse.status).toBe(200);
    expect((await mismatchedIfRangeResponse.arrayBuffer()).byteLength).toBe(
      expectedBytes.byteLength,
    );

    const unsatisfiableResponse = await GET(
      new NextRequest(
        `https://localhost:3000/mock/api/threads/${TEXT_DEMO_THREAD_ID}/artifacts/mnt/user-data/outputs/orchestrator-runbook.md`,
        { headers: { Range: `bytes=${expectedBytes.byteLength + 10}-` } },
      ),
      {
        params: Promise.resolve({
          thread_id: TEXT_DEMO_THREAD_ID,
          artifact_path: [
            "mnt",
            "user-data",
            "outputs",
            "orchestrator-runbook.md",
          ],
        }),
      },
    );
    expect(unsatisfiableResponse.status).toBe(416);
    expect(unsatisfiableResponse.headers.get("Content-Range")).toBe(
      `bytes */${expectedBytes.byteLength}`,
    );
    expect(parseByteRangeHeader("bytes=0-1048575", 0)).toEqual({
      kind: "unsatisfiable",
    });

    const coalescedResponse = await GET(
      new NextRequest(
        `https://localhost:3000/mock/api/threads/${TEXT_DEMO_THREAD_ID}/artifacts/mnt/user-data/outputs/orchestrator-runbook.md`,
        { headers: { Range: "bytes=0-1,2-3" } },
      ),
      {
        params: Promise.resolve({
          thread_id: TEXT_DEMO_THREAD_ID,
          artifact_path: [
            "mnt",
            "user-data",
            "outputs",
            "orchestrator-runbook.md",
          ],
        }),
      },
    );
    expect(coalescedResponse.status).toBe(206);
    expect(coalescedResponse.headers.get("Content-Range")).toBe(
      `bytes 0-3/${expectedBytes.byteLength}`,
    );
    expect(Buffer.from(await coalescedResponse.arrayBuffer())).toEqual(
      expectedBytes.subarray(0, 4),
    );

    const disjointResponse = await GET(
      new NextRequest(
        `https://localhost:3000/mock/api/threads/${TEXT_DEMO_THREAD_ID}/artifacts/mnt/user-data/outputs/orchestrator-runbook.md`,
        { headers: { Range: "bytes=0-1,10-11" } },
      ),
      {
        params: Promise.resolve({
          thread_id: TEXT_DEMO_THREAD_ID,
          artifact_path: [
            "mnt",
            "user-data",
            "outputs",
            "orchestrator-runbook.md",
          ],
        }),
      },
    );
    expect(disjointResponse.status).toBe(200);
    expect((await disjointResponse.arrayBuffer()).byteLength).toBe(
      expectedBytes.byteLength,
    );

    expect(parseByteRangeHeader("bytes=10-20, 0-9 ,15-30", 100)).toEqual({
      kind: "range",
      start: 0,
      end: 30,
    });
    expect(parseByteRangeHeader("bytes=0-1,500-", 100)).toEqual({
      kind: "range",
      start: 0,
      end: 1,
    });
    expect(parseByteRangeHeader("bytes=500-,600-700", 100)).toEqual({
      kind: "unsatisfiable",
    });
    expect(parseByteRangeHeader("bytes=0-1,abc", 100)).toEqual({
      kind: "invalid",
    });
    expect(parseByteRangeHeader("bytes=10-5", 100)).toEqual({
      kind: "unsatisfiable",
    });
    expect(parseByteRangeHeader("bytes=99999999999999999999-", 100)).toEqual({
      kind: "unsatisfiable",
    });
    expect(parseByteRangeHeader("bytes=0-99999999999999999999", 100)).toEqual({
      kind: "range",
      start: 0,
      end: 99,
    });
    expect(parseByteRangeHeader("bytes=-99999999999999999999", 100)).toEqual({
      kind: "range",
      start: 0,
      end: 99,
    });
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("rejects traversal and unknown artifacts with 404 without self-fetch", async () => {
    const fetchMock = rs.spyOn(globalThis, "fetch");
    const request = new NextRequest(
      "https://localhost:3000/mock/api/threads/thread/artifacts/file",
    );

    for (const [threadId, artifactPath] of [
      [
        TEXT_DEMO_THREAD_ID,
        ["mnt", "user-data", "outputs", "..", "thread.json"],
      ],
      [
        TEXT_DEMO_THREAD_ID,
        ["mnt", "user-data", "outputs", "%2e%2e", "thread.json"],
      ],
      [
        "../package.json",
        ["mnt", "user-data", "outputs", "orchestrator-runbook.md"],
      ],
      [TEXT_DEMO_THREAD_ID, ["mnt", "user-data", "outputs", "missing.txt"]],
    ] as const) {
      const response = await GET(request, {
        params: Promise.resolve({
          thread_id: threadId,
          artifact_path: [...artifactPath],
        }),
      });
      expect(response.status).toBe(404);
    }

    expect(fetchMock).not.toHaveBeenCalled();
  });
});

describe("static thread mock routes", () => {
  afterEach(() => {
    rs.restoreAllMocks();
  });

  it("serves thread search directly from disk without self-fetch on https origins", async () => {
    const fetchMock = rs.spyOn(globalThis, "fetch");
    const request = new Request(
      "https://localhost:3000/mock/api/threads/search",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ limit: 3, offset: 0, sortOrder: "desc" }),
      },
    );

    const response = await postSearch(request);
    expect(fetchMock).not.toHaveBeenCalled();
    expect(response.status).toBe(200);
    const threads = (await response.json()) as Array<{ thread_id: string }>;
    expect(threads).toHaveLength(3);
    for (const thread of threads) {
      expect(DEMO_THREAD_IDS).toContain(thread.thread_id);
    }
  });

  it("serves thread history directly from disk without self-fetch and rejects invalid IDs", async () => {
    const fetchMock = rs.spyOn(globalThis, "fetch");
    const request = new NextRequest(
      `https://localhost:3000/mock/api/threads/${DOWNLOAD_DEMO_THREAD_ID}/history`,
      { method: "POST" },
    );

    const okResponse = await postHistory(request, {
      params: Promise.resolve({ thread_id: DOWNLOAD_DEMO_THREAD_ID }),
    });
    expect(okResponse.status).toBe(200);
    const history = (await okResponse.json()) as Array<{
      values?: { messages?: unknown[] };
    }>;
    expect(Array.isArray(history)).toBe(true);
    expect(history[0]?.values?.messages?.length).toBeGreaterThan(0);

    const missingResponse = await postHistory(request, {
      params: Promise.resolve({ thread_id: "../package.json" }),
    });
    expect(missingResponse.status).toBe(404);
    expect(fetchMock).not.toHaveBeenCalled();
  });
});
