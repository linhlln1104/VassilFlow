import { GatewayApiError, throwGatewayApiError } from "@/core/api/errors";
import { fetch } from "@/core/api/fetcher";
import { getBackendBaseURL } from "@/core/config";

import type {
  ModelOutcome,
  UsageRunFilter,
  UsageRunsResponse,
  UsageSummary,
} from "./types";

async function readConsole<T>(path: string, signal?: AbortSignal): Promise<T> {
  const response = await fetch(`${getBackendBaseURL()}/api/console/${path}`, {
    signal,
  });
  if (!response.ok) {
    await throwGatewayApiError(response, "Unable to load usage data");
  }
  return response.json() as Promise<T>;
}

export interface UsageTimezone {
  name?: string;
  offsetMinutes: number;
}

/** One report over the last `days` local days, dated in the browser's zone. */
async function readWindow<T>(
  report: "usage" | "outcomes",
  days: number,
  timezone: UsageTimezone,
  signal?: AbortSignal,
): Promise<T> {
  const query = new URLSearchParams({
    days: String(days),
    tz_offset_minutes: String(timezone.offsetMinutes),
  });
  if (timezone.name && !/^[+-]/.test(timezone.name)) {
    query.set("timezone", timezone.name);
    try {
      return await readConsole<T>(`${report}?${query.toString()}`, signal);
    } catch (error) {
      if (!(error instanceof GatewayApiError) || error.status !== 422)
        throw error;
      query.delete("timezone");
    }
  }
  return readConsole<T>(`${report}?${query.toString()}`, signal);
}

export function fetchUsage(
  days: number,
  timezone: UsageTimezone,
  signal?: AbortSignal,
): Promise<UsageSummary> {
  return readWindow("usage", days, timezone, signal);
}

export async function fetchModelOutcomes(
  days: number,
  timezone: UsageTimezone,
  signal?: AbortSignal,
): Promise<ModelOutcome[]> {
  const body = await readWindow<{ models?: ModelOutcome[] }>(
    "outcomes",
    days,
    timezone,
    signal,
  );
  return Array.isArray(body.models) ? body.models : [];
}

export function fetchUsageRuns(
  offset: number,
  status: UsageRunFilter,
  signal?: AbortSignal,
): Promise<UsageRunsResponse> {
  const query = new URLSearchParams({ limit: "20", offset: String(offset) });
  if (status !== "all") query.set("status", status);
  return readConsole(`runs?${query.toString()}`, signal);
}
