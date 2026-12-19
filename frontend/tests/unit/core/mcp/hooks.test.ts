import { beforeEach, describe, expect, it, rs } from "@rstest/core";
import { QueryClient } from "@tanstack/react-query";

rs.mock("@/core/api/fetcher", () => ({
  fetch: rs.fn(),
}));

import { fetch } from "@/core/api/fetcher";
import { MCPConfigRequestError, loadMCPConfig } from "@/core/mcp/api";
import { applyMCPServerChange } from "@/core/mcp/hooks";

const mockedFetch = rs.mocked(fetch);

function makeClient() {
  return new QueryClient({
    defaultOptions: {
      queries: {
        retryDelay: 0,
      },
    },
  });
}

describe("useMCPConfig retry policy", () => {
  beforeEach(() => {
    mockedFetch.mockReset();
  });

  it("does not retry when loadMCPConfig throws MCPConfigRequestError (403)", async () => {
    mockedFetch.mockResolvedValue({
      ok: false,
      status: 403,
      json: async () => ({ detail: "Forbidden" }),
    } as Response);

    const client = makeClient();
    await expect(
      client.fetchQuery({
        queryKey: ["mcpConfig"],
        queryFn: () => loadMCPConfig(),
        retry: (count, error) =>
          !(error instanceof MCPConfigRequestError) && count < 3,
      }),
    ).rejects.toBeInstanceOf(MCPConfigRequestError);

    expect(mockedFetch).toHaveBeenCalledTimes(1);
  });

  it("retries up to 3 times on generic errors", async () => {
    mockedFetch.mockRejectedValue(new Error("network down"));

    const client = makeClient();
    await expect(
      client.fetchQuery({
        queryKey: ["mcpConfig"],
        queryFn: () => loadMCPConfig(),
        retry: (count, error) =>
          !(error instanceof MCPConfigRequestError) && count < 3,
      }),
    ).rejects.toThrow("network down");

    // initial + 3 retries = 4 calls
    expect(mockedFetch).toHaveBeenCalledTimes(4);
  });

  it("does not retry on MCPConfigRequestError 5xx either (deterministic typed error)", async () => {
    mockedFetch.mockResolvedValue({
      ok: false,
      status: 500,
      json: async () => ({ detail: "Boom" }),
    } as Response);

    const client = makeClient();
    await expect(
      client.fetchQuery({
        queryKey: ["mcpConfig"],
        queryFn: () => loadMCPConfig(),
        retry: (count, error) =>
          !(error instanceof MCPConfigRequestError) && count < 3,
      }),
    ).rejects.toBeInstanceOf(MCPConfigRequestError);

    expect(mockedFetch).toHaveBeenCalledTimes(1);
  });
});

describe("applyMCPServerChange", () => {
  const server = { enabled: true, description: "", url: "https://mcp.test" };

  beforeEach(() => {
    mockedFetch.mockReset();
    mockedFetch.mockResolvedValue({
      ok: true,
      json: async () => ({ mcp_servers: {} }),
    } as Response);
  });

  it("sends only the server being changed", async () => {
    await applyMCPServerChange({
      operation: "create",
      servers: { docs: server },
    });
    await applyMCPServerChange({
      operation: "update",
      serverName: "docs",
      server,
    });

    const [create, update] = mockedFetch.mock.calls;
    expect(create![0]).toMatch(/\/api\/mcp\/config\/servers$/);
    expect(create![1]?.method).toBe("POST");
    expect(JSON.parse(create![1]?.body as string)).toEqual({
      mcp_servers: { docs: server },
    });
    expect(update![0]).toMatch(/\/api\/mcp\/config\/server$/);
    expect(update![1]?.method).toBe("PUT");
    expect(JSON.parse(update![1]?.body as string)).toEqual({
      server_name: "docs",
      server,
    });
  });

  it("encodes the name when deleting and reports the server's reason", async () => {
    mockedFetch.mockResolvedValue({
      ok: false,
      status: 404,
      json: async () => ({ detail: "not found" }),
    } as Response);

    await expect(
      applyMCPServerChange({ operation: "delete", serverName: "a/b c" }),
    ).rejects.toThrow("not found");
    expect(mockedFetch.mock.calls[0]![0]).toMatch(/\/servers\/a%2Fb%20c$/);
    expect(mockedFetch.mock.calls[0]![1]).toEqual({ method: "DELETE" });
  });
});
