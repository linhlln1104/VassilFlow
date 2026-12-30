import { describe, expect, it } from "@rstest/core";

import { enUS, zhCN } from "@/core/i18n";
import { runVerificationNotice } from "@/core/threads/run-verification";

function payload(overrides: Record<string, unknown>) {
  return {
    run_id: "run-1",
    recorded: true,
    verdict: "unverified",
    reasons: [],
    status: "success",
    stop_reason: null,
    files_written: 0,
    files_checked: 0,
    files_failing: [],
    files_failing_count: 0,
    tests: {},
    ...overrides,
  };
}

describe("runVerificationNotice", () => {
  it("names the files that do not parse", () => {
    const notice = runVerificationNotice(
      payload({
        verdict: "failed",
        reasons: ["syntax_errors"],
        files_written: 5,
        files_failing: [
          { path: "/mnt/user-data/outputs/LoGachERP/js/app.js", error: "x" },
          { path: "/mnt/user-data/outputs/LoGachERP/data.json", error: "y" },
        ],
        files_failing_count: 4,
      }),
      enUS,
    );
    expect(notice?.severity).toBe("error");
    expect(notice?.message).toContain("4 written files do not parse");
    expect(notice?.message).toContain("js/app.js, LoGachERP/data.json");
  });

  it("names the referenced files that do not exist", () => {
    const notice = runVerificationNotice(
      payload({
        verdict: "failed",
        reasons: ["missing_references", "stopped_early"],
        files_written: 7,
        missing_references: [
          {
            path: "/mnt/user-data/outputs/site/index.html",
            missing: "/mnt/user-data/outputs/site/js/views-master.js",
          },
        ],
        missing_references_count: 3,
      }),
      enUS,
    );
    expect(notice?.severity).toBe("error");
    expect(notice?.message).toContain("3 files that do not exist");
    expect(notice?.message).toContain("js/views-master.js");
  });

  it("names the files whose API calls have no backend route", () => {
    const path = "/mnt/user-data/workspace/erp/frontend/js/lo.js";
    const notice = runVerificationNotice(
      payload({
        verdict: "failed",
        reasons: ["api_mismatch"],
        files_written: 3,
        api_mismatches: [
          { path, call: "line 134 PATCH /lo/{}/trang-thai: no such path" },
          { path, call: "line 150 DELETE /lo/{}: no such path" },
        ],
        api_mismatches_count: 2,
      }),
      enUS,
    );
    expect(notice?.severity).toBe("error");
    expect(notice?.message).toContain("2 API calls have no matching route");
    expect(notice?.message).toContain("(js/lo.js)");
  });

  it("reports failed tests, partial and untested work", () => {
    expect(
      runVerificationNotice(
        payload({ verdict: "failed", reasons: ["tests_failed"] }),
        enUS,
      )?.severity,
    ).toBe("error");
    expect(
      runVerificationNotice(
        payload({ verdict: "partial", files_written: 8 }),
        enUS,
      ),
    ).toEqual({
      severity: "warning",
      message: expect.stringContaining("after changing 8 files"),
    });
    expect(
      runVerificationNotice(
        payload({ files_written: 1, files_checked: 1 }),
        zhCN,
      ),
    ).toEqual({
      severity: "info",
      message: expect.stringContaining("已修改 1 个文件"),
    });
    expect(
      runVerificationNotice(payload({ verdict: "success" }), enUS)?.severity,
    ).toBe("success");
  });

  it("stays quiet when there is nothing to tell", () => {
    expect(runVerificationNotice(payload({}), enUS)).toBeNull();
    // A price list or another text file needs no test.
    expect(
      runVerificationNotice(payload({ files_written: 2 }), enUS),
    ).toBeNull();
    expect(
      runVerificationNotice(
        payload({ recorded: false, verdict: "unverified", files_written: 3 }),
        enUS,
      ),
    ).toBeNull();
    expect(
      runVerificationNotice(payload({ verdict: "interrupted" }), enUS),
    ).toBeNull();
    expect(
      runVerificationNotice(
        payload({ verdict: "failed", reasons: ["run_error"] }),
        enUS,
      ),
    ).toBeNull();
    expect(runVerificationNotice(null, enUS)).toBeNull();
    expect(runVerificationNotice("failed", enUS)).toBeNull();
  });
});
