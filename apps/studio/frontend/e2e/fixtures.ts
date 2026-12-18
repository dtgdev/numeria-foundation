import { test as base, expect } from "@playwright/test";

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
