import { readFileSync, readdirSync } from "node:fs";
import { join, relative } from "node:path";

import { describe, expect, it } from "@rstest/core";

import {
  DEMO_THREAD_IDS,
  isDemoThreadId,
  pathOfPublicDemoThread,
  resolveStaticDemoArtifact,
  STATIC_DEMO_ARTIFACTS,
} from "@/core/threads/static-demo";

function listFiles(root: string, directory = root): string[] {
  return readdirSync(directory, { withFileTypes: true }).flatMap((entry) => {
    const path = join(directory, entry.name);
    return entry.isDirectory()
      ? listFiles(root, path)
      : [relative(root, path).replaceAll("\\", "/")];
  });
}

describe("resolveStaticDemoArtifact", () => {
  const threadId = "vf-demo-orchestrator-run";

  it("resolves a manifest-owned artifact", () => {
    expect(
      resolveStaticDemoArtifact(threadId, [
        "mnt",
        "user-data",
        "outputs",
        "orchestrator-runbook.md",
      ]),
    ).toBe(
      `/demo/threads/${threadId}/user-data/outputs/orchestrator-runbook.md`,
    );
  });

  it.each([
    ["unknown", ["mnt", "user-data", "outputs", "orchestrator-runbook.md"]],
    [threadId, ["mnt", "user-data", "outputs", "missing.txt"]],
    [threadId, ["mnt", "user-data", "outputs", "..", "thread.json"]],
    [threadId, ["mnt", "user-data", "outputs", "%2e%2e", "thread.json"]],
    [threadId, ["mnt", "user-data", "outputs%2F..%2Fthread.json"]],
  ])("rejects an unknown or unsafe path", (candidateThreadId, segments) => {
    expect(resolveStaticDemoArtifact(candidateThreadId, segments)).toBeNull();
  });

  it("keeps the deterministic manifest in sync with the checked-in fixtures", () => {
    const threadsRoot = join(
      import.meta.dirname,
      "../../../../public/demo/threads",
    );
    const fixtureThreadIds = readdirSync(threadsRoot, { withFileTypes: true })
      .filter((entry) => entry.isDirectory())
      .map((entry) => entry.name)
      .sort();

    expect([...DEMO_THREAD_IDS].sort()).toEqual(fixtureThreadIds);
    expect(Object.keys(STATIC_DEMO_ARTIFACTS).sort()).toEqual(fixtureThreadIds);

    for (const fixtureThreadId of fixtureThreadIds) {
      const fixtureFiles = listFiles(join(threadsRoot, fixtureThreadId))
        .filter((path) => path !== "thread.json")
        .sort();
      expect(
        [...(STATIC_DEMO_ARTIFACTS[fixtureThreadId] ?? [])].sort(),
      ).toEqual(fixtureFiles);
    }
  });
});

describe("public demo threads", () => {
  it("opens with the orchestrator run and declares only artifacts that exist", () => {
    expect(DEMO_THREAD_IDS[0]).toBe("vf-demo-orchestrator-run");
    for (const threadId of DEMO_THREAD_IDS) {
      const thread = JSON.parse(
        readFileSync(
          join(
            import.meta.dirname,
            "../../../../public/demo/threads",
            threadId,
            "thread.json",
          ),
          "utf8",
        ),
      ) as {
        values: { title: string; artifacts: string[]; messages: unknown[] };
      };
      expect(thread.values.title).not.toBe("");
      expect(thread.values.messages.length).toBeGreaterThan(0);
      expect(
        thread.values.artifacts
          .map((path) => path.replace(/^\/mnt\//, ""))
          .sort(),
      ).toEqual([...(STATIC_DEMO_ARTIFACTS[threadId] ?? [])].sort());
    }
  });

  it("recognizes only bundled demo thread IDs", () => {
    expect(isDemoThreadId(DEMO_THREAD_IDS[0])).toBe(true);
    expect(isDemoThreadId("not-a-demo-thread")).toBe(false);
  });

  it("builds an encoded public route in mock mode", () => {
    expect(pathOfPublicDemoThread("thread/id?")).toBe(
      "/showcase/thread%2Fid%3F",
    );
  });
});
