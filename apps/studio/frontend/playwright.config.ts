/**
 * Playwright e2e suite (canon-write-integrity §9).
 *
 * Runs the Studio against a synthetic foundation built in the OS temp
 * folder -- never the real knowledge/. Chromium only. Every request to a
 * host other than localhost is blocked in the tests (see e2e/fixtures.ts),
 * and provider API keys are blanked, so no paid generation can run.
 *
 * Ports: E2E_API_PORT (default 8031) and E2E_WEB_PORT (default 5191).
 * Python: E2E_PYTHON (default "python3") must have the backend
 * requirements installed.
 */
import { execFileSync } from "node:child_process";
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { defineConfig, devices } from "@playwright/test";

const here = path.dirname(fileURLToPath(import.meta.url));
const python = process.env.E2E_PYTHON ?? "python3";
const apiPort = Number(process.env.E2E_API_PORT ?? 8031);
const webPort = Number(process.env.E2E_WEB_PORT ?? 5191);

// Build the synthetic root once, in the main process; workers inherit it.
if (!process.env.NUMERIA_E2E_ROOT) {
  const parent = mkdtempSync(path.join(tmpdir(), "numeria-e2e-"));
  const root = path.join(parent, "fix-repo");
  rmSync(root, { recursive: true, force: true });
  execFileSync(python, [path.join(here, "e2e", "build_fixture.py"), root], { stdio: "inherit" });
  process.env.NUMERIA_E2E_ROOT = root;
}

const serverEnv = {
  ...process.env,
  NUMERIA_CANON_ROOT: process.env.NUMERIA_E2E_ROOT as string,
  NUMERIA_STUDIO_EXTRA_ORIGINS: `http://127.0.0.1:${webPort},http://localhost:${webPort}`,
  // B1: passkeys belong to the site `localhost`, and the session cookie is
  // SameSite=Strict, so the Studio and its API are both on localhost.
  VITE_NUMERIA_API_BASE_URL: `http://localhost:${apiPort}`,
  ANTHROPIC_API_KEY: "",
  OPENAI_API_KEY: "",
  // C4: never load the backend's .env, which may hold a real key.
  NUMERIA_NO_DOTENV: "1",
};

export default defineConfig({
  testDir: "e2e",
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: {
    baseURL: `http://localhost:${webPort}`,
    trace: "retain-on-failure",
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: [
    {
      command: `${python} -m uvicorn app.main:app --host 127.0.0.1 --port ${apiPort}`,
      cwd: path.join(here, "..", "backend"),
      url: `http://127.0.0.1:${apiPort}/api/graph/summary`,
      env: serverEnv,
      reuseExistingServer: false,
      timeout: 60_000,
    },
    {
      command: `npx vite --host 127.0.0.1 --port ${webPort} --strictPort`,
      cwd: here,
      url: `http://127.0.0.1:${webPort}`,
      env: serverEnv,
      reuseExistingServer: false,
      timeout: 60_000,
    },
  ],
});
