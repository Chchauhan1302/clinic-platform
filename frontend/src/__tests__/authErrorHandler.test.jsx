import { describe, it, expect, vi, beforeEach } from "vitest";
import { makeAuthErrorHandler } from "../services/authErrorHandler";

describe("makeAuthErrorHandler", () => {
  let deps;
  beforeEach(() => {
    deps = {
      getRefreshToken: vi.fn(() => "refresh-abc"),
      setAccessToken: vi.fn(),
      logout: vi.fn(),
      doRefresh: vi.fn(() => Promise.resolve({ data: { access_token: "new-access" } })),
      retry: vi.fn(() => Promise.resolve("RETRIED_OK")),
    };
  });

  it("on 401, refreshes and retries the original request", async () => {
    const handler = makeAuthErrorHandler(deps);
    const result = await handler({ response: { status: 401 }, config: { url: "/api/patients", headers: {} } });
    expect(deps.doRefresh).toHaveBeenCalledWith("refresh-abc");
    expect(deps.setAccessToken).toHaveBeenCalledWith("new-access");
    expect(result).toBe("RETRIED_OK");
    expect(deps.logout).not.toHaveBeenCalled();
  });

  it("logs out if refresh fails", async () => {
    deps.doRefresh = vi.fn(() => Promise.reject(new Error("expired")));
    const handler = makeAuthErrorHandler(deps);
    await expect(
      handler({ response: { status: 401 }, config: { url: "/api/patients", headers: {} } })
    ).rejects.toBeTruthy();
    expect(deps.logout).toHaveBeenCalled();
  });

  it("does not refresh on a 401 from the refresh endpoint itself", async () => {
    const handler = makeAuthErrorHandler(deps);
    await expect(
      handler({ response: { status: 401 }, config: { url: "/api/auth/refresh", headers: {} } })
    ).rejects.toBeTruthy();
    expect(deps.doRefresh).not.toHaveBeenCalled();
    expect(deps.logout).toHaveBeenCalled();
  });

  it("does not retry more than once", async () => {
    const handler = makeAuthErrorHandler(deps);
    await expect(
      handler({ response: { status: 401 }, config: { url: "/api/patients", headers: {}, _retried: true } })
    ).rejects.toBeTruthy();
    expect(deps.doRefresh).not.toHaveBeenCalled();
  });
});
