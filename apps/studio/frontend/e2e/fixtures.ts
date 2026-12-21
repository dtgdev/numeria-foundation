import { test as base, expect } from "@playwright/test";
import type { Page } from "@playwright/test";

/** Every test: block all traffic that isn't to the local Studio servers,
 * and fail the test if anything tried (Canon Write Access Hardening C4:
 * no external provider may ever be contacted). */
export const test = base.extend({
  page: async ({ page }, provide) => {
    const blocked: string[] = [];
    // Only non-local requests are intercepted, so local requests reach the
    // Studio servers exactly as the browser sends them (no-cors included).
    const isExternal = (url: URL) =>
      (url.protocol === "http:" || url.protocol === "https:" || url.protocol === "ws:" || url.protocol === "wss:") &&
      url.hostname !== "127.0.0.1" &&
      url.hostname !== "localhost";
    await page.route(isExternal, (route) => {
      blocked.push(route.request().url());
      return route.abort();
    });
    await provide(page);
    expect(blocked, "requests to external hosts (C4)").toEqual([]);
  },
});

export { expect };

export const API = `http://127.0.0.1:${process.env.E2E_API_PORT ?? 8031}`;
export const WEB = `http://127.0.0.1:${process.env.E2E_WEB_PORT ?? 5191}`;

/** What the Studio sends on every call to its backend (A3). Requests made
 * from the test process (page.request) send it explicitly. */
export const STUDIO_HEADERS = { Origin: WEB, "X-Numeria-Request": "1" };

/** Synthetic users and workspaces from the backend test foundation (Studio Draft Lane D10-D12). */
export const FIX = {
  workspace: "NUM-WS-000001",
  otherWorkspace: "NUM-WS-000002",
  owner: "NUM-USR-000001",
  editor: "NUM-USR-000002",
  viewer: "NUM-USR-000003",
  outsider: "NUM-USR-000004",
};

/** Sign the page's browser context in as a synthetic user (the session cookie is shared with page.request). */
export async function signIn(page: Page, userId: string = FIX.owner): Promise<void> {
  const response = await page.request.post(`${API}/api/auth/login`, {
    data: { identifier: userId },
    headers: STUDIO_HEADERS,
  });
  expect(response.status()).toBe(200);
}
