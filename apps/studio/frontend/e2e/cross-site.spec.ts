/**
 * Canon Write Access Hardening A3, acceptance §5.1 item 7: a real page on
 * another origin, in Chromium, can't make the local backend write Canon --
 * even while the owner is signed in (the session cookie is SameSite=None,
 * so the browser does send it cross-site). Synthetic foundation only.
 */
import { createHash } from "node:crypto";
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { createServer } from "node:http";
import path from "node:path";

import { API, expect, signIn, test } from "./fixtures";

/** Canon routes a web page could send without a CORS preflight before A3
 * (Appendix A "simple request"), with synthetic IDs that exist or don't --
 * either way nothing may be written. */
const SIMPLE_ROUTES = [
  "/api/artwork-authoring/artwork-takes/NUM-ATK-000001/approve",
  "/api/artwork-authoring/artwork-takes/NUM-ATK-000001/publish",
  "/api/artwork-authoring/artwork/NUM-ART-000001/generate",
  "/api/voice-authoring/voice-lines/NUM-VL-000001/generate",
  "/api/voice-authoring/takes/NUM-VTK-000001/publish",
  "/api/galaxies/NUM-GAL-000001/approve",
  "/api/constellations/NUM-CON-000001/approve",
];
const ATTACKER_PORT = Number(process.env.E2E_ATTACKER_PORT ?? 5998);
const ATTACKER = `http://localhost:${ATTACKER_PORT}`;

function canonDigest(): string {
  const root = process.env.NUMERIA_E2E_ROOT;
  if (!root) throw new Error("NUMERIA_E2E_ROOT is not set");
  const hash = createHash("sha256");
  const walk = (dir: string) => {
    if (!existsSync(dir)) return;
    for (const name of readdirSync(dir).sort()) {
      const full = path.join(dir, name);
      if (name === ".write.lock") continue;
      if (statSync(full).isDirectory()) walk(full);
      else hash.update(full).update(readFileSync(full));
    }
  };
  walk(path.join(root, "knowledge"));
  walk(path.join(root, "canon-integrity"));
  return hash.digest("hex");
}

test("a page on another origin can't write Canon through the signed-in session", async ({ page }) => {
  await signIn(page);
  const before = canonDigest();

  const statuses: number[] = [];
  page.on("response", (response) => {
    if (response.url().startsWith(API) && response.request().method() === "POST") {
      statuses.push(response.status());
    }
  });

  // The attacker's page: a real server on an origin the backend doesn't allow.
  const attacker = createServer((_, response) => {
    response.writeHead(200, { "Content-Type": "text/html" });
    response.end("<!doctype html><title>elsewhere</title><body></body>");
  });
  await new Promise<void>((resolve) => attacker.listen(ATTACKER_PORT, "127.0.0.1", resolve));
  await page.goto(`${ATTACKER}/attack.html`);

  const outcome = await page.evaluate(
    async ({ api, routes }) => {
      const results: string[] = [];
      // 1. No-body "simple" requests (no preflight).
      for (const route of routes) {
        try {
          await fetch(api + route, { method: "POST", mode: "no-cors", credentials: "include" });
          results.push("sent");
        } catch {
          results.push("network-error");
        }
      }
      // 2. A preflighted JSON write with the Studio's header: the preflight must fail.
      try {
        await fetch(`${api}/api/creator/characters/publish`, {
          method: "POST",
          credentials: "include",
          headers: { "Content-Type": "application/json", "X-Numeria-Request": "1" },
          body: JSON.stringify({
            name: "FIX Cross Site Attack",
            role: "x",
            summary: "x",
            personality: [],
            power: "x",
            educational_mission: "x",
          }),
        });
        results.push("preflighted-write-allowed");
      } catch {
        results.push("preflight-refused");
      }
      return results;
    },
    { api: API, routes: SIMPLE_ROUTES },
  );
  // No-cors requests are sent (opaque responses); the preflighted write never is.
  expect(outcome).toEqual([...SIMPLE_ROUTES.map(() => "sent"), "preflight-refused"]);

  // 3. A classic form POST (navigates the page to the backend's answer).
  await page.goto(`${ATTACKER}/attack.html`);
  await page.evaluate((action) => {
    const form = document.createElement("form");
    form.method = "POST";
    form.action = action;
    form.enctype = "multipart/form-data";
    document.body.appendChild(form);
    form.submit();
  }, `${API}/api/artwork-authoring/artwork/NUM-ART-000001/takes/upload`);
  await page.waitForLoadState("load");
  await expect(page.locator("body")).toContainText("cross_site_refused");

  // Every POST that reached the backend was refused before its handler ran.
  expect(statuses.length).toBeGreaterThanOrEqual(SIMPLE_ROUTES.length + 1);
  expect(statuses.every((status) => status === 403)).toBe(true);
  expect(canonDigest()).toBe(before);
  await new Promise((resolve) => attacker.close(resolve));
});

test("the Studio itself still writes, sending the header automatically", async ({ page }) => {
  await signIn(page);
  await page.goto("/");
  const status = await page.evaluate(async (api) => {
    const response = await fetch(`${api}/api/creator/characters/publish`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        name: "FIX Studio Origin Write",
        role: "FIX role",
        summary: "A synthetic character written from the Studio's own page.",
        personality: [],
        power: "FIX power",
        educational_mission: "A synthetic educational mission.",
      }),
    });
    return response.status;
  }, API);
  expect(status).toBe(201);
});

test("signed out, the Studio says so", async ({ page }) => {
  await page.goto("/studio");
  await expect(page.getByTestId("canon-access-notice")).toHaveText("Sign in to make changes.");
});
