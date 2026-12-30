import type { Translations } from "../i18n/locales";

/**
 * Notice for a finished run's verification verdict
 * (backend/docs/RUN_VERIFICATION.md). The verdict comes from checks the
 * harness ran itself, so it can disagree with the agent's own report.
 */
export type RunVerificationNotice = {
  severity: "success" | "info" | "warning" | "error";
  message: string;
};

function count(value: unknown): number {
  return typeof value === "number" && Number.isInteger(value) && value >= 0
    ? value
    : 0;
}

function shortPath(path: unknown): string | null {
  if (typeof path !== "string" || !path.trim()) return null;
  const parts = path.trim().split(/[\\/]/);
  return parts.slice(-2).join("/").slice(0, 80);
}

/**
 * Turn a verification payload into a localized notice, or null when there is
 * nothing to tell: no verdict recorded, a run that changed nothing, a paused
 * or cancelled run. The payload is server data, so every field is narrowed.
 */
export function runVerificationNotice(
  payload: unknown,
  t: Translations,
): RunVerificationNotice | null {
  if (typeof payload !== "object" || payload === null) return null;
  const p = payload as Record<string, unknown>;
  if (p.recorded !== true) return null;
  const text = t.conversation.runVerification;
  const reasons = Array.isArray(p.reasons) ? p.reasons : [];
  const written = count(p.files_written);
  switch (p.verdict) {
    case "success":
      return { severity: "success", message: text.success };
    case "failed": {
      if (reasons.includes("syntax_errors")) {
        const failing = Array.isArray(p.files_failing) ? p.files_failing : [];
        const names = failing
          .map((item) =>
            typeof item === "object" && item !== null
              ? shortPath((item as Record<string, unknown>).path)
              : null,
          )
          .filter((name): name is string => name !== null)
          .slice(0, 3);
        const total = Math.max(count(p.files_failing_count), names.length);
        return {
          severity: "error",
          message: text.syntaxErrors(total, names.join(", ")),
        };
      }
      if (reasons.includes("missing_references")) {
        const refs = Array.isArray(p.missing_references)
          ? p.missing_references
          : [];
        const names = refs
          .map((item) =>
            typeof item === "object" && item !== null
              ? shortPath((item as Record<string, unknown>).missing)
              : null,
          )
          .filter((name): name is string => name !== null)
          .slice(0, 3);
        const total = Math.max(count(p.missing_references_count), names.length);
        return {
          severity: "error",
          message: text.missingReferences(total, names.join(", ")),
        };
      }
      if (reasons.includes("api_mismatch")) {
        const mismatches = Array.isArray(p.api_mismatches)
          ? p.api_mismatches
          : [];
        const names = mismatches
          .map((item) =>
            typeof item === "object" && item !== null
              ? shortPath((item as Record<string, unknown>).path)
              : null,
          )
          .filter((name): name is string => name !== null);
        const total = Math.max(count(p.api_mismatches_count), names.length);
        return {
          severity: "error",
          message: text.apiMismatches(
            total,
            [...new Set(names)].slice(0, 3).join(", "),
          ),
        };
      }
      if (reasons.includes("tests_failed")) {
        return { severity: "error", message: text.testsFailed };
      }
      return null;
    }
    case "partial":
      return { severity: "warning", message: text.partial(written) };
    case "unverified":
      // No file with a syntax to check means no code, so no test was due.
      return written > 0 && count(p.files_checked) > 0
        ? { severity: "info", message: text.untested(written) }
        : null;
    default:
      return null;
  }
}
