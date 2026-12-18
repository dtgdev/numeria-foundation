import { test as base, expect } from "@playwright/test";
import type { Page } from "@playwright/test";

/** Every test: block all traffic that isn't to the local Studio servers. */
export const test = base.extend({
  page: async ({ page }, provide) => {
    await page.route("**/*", (route) => {
      const host = new URL(route.request().url()).hostname;
      if (host === "127.0.0.1" || host === "localhost") return route.continue();
      return route.abort();
    });
    await provide(page);
  },
});

export { expect };

export const API = `http://127.0.0.1:${process.env.E2E_API_PORT ?? 8031}`;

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
  const response = await page.request.post(`${API}/api/auth/login`, { data: { identifier: userId } });
  expect(response.status()).toBe(200);
}

export const WORKSPACE_HEADER = { "X-Numeria-Workspace": FIX.workspace };
