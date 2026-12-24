/**
 * Passkey sign-in in a real browser (Canon Write Access Hardening B1, plan §4).
 *
 * Chromium's virtual authenticator (DevTools WebAuthn domain) plays the
 * passkey: it keeps a P-256 key in memory and answers Face ID-style user
 * verification automatically. No real device, account or network is used;
 * the synthetic FIX- root comes from playwright.config.ts.
 */

import { execFileSync } from "node:child_process";
import path from "node:path";

import { expect, test } from "./fixtures";
import type { Page } from "@playwright/test";

import { API, FIX, STUDIO_HEADERS } from "./fixtures";

const here = path.dirname(new URL(import.meta.url).pathname);
const python = process.env.E2E_PYTHON ?? "python3";

function enrolmentCode(userId: string = FIX.owner): string {
  const root = process.env.NUMERIA_E2E_ROOT;
  if (!root) throw new Error("NUMERIA_E2E_ROOT is not set");
  const forgeSrc = path.resolve(here, "..", "..", "..", "..", "packages", "numeria-forge", "src");
  const output = execFileSync(
    python,
    ["-m", "numeria_forge.cli", "auth", "enrol", "--user", userId, "--path", root, "--json"],
    { env: { ...process.env, PYTHONPATH: [forgeSrc, process.env.PYTHONPATH ?? ""].join(path.delimiter) } },
  ).toString();
  return JSON.parse(output).code as string;
}

async function addVirtualAuthenticator(page: Page): Promise<void> {
  const cdp = await page.context().newCDPSession(page);
  await cdp.send("WebAuthn.enable");
  await cdp.send("WebAuthn.addVirtualAuthenticator", {
    options: {
      protocol: "ctap2",
      transport: "internal",
      hasResidentKey: true,
      hasUserVerification: true,
      isUserVerified: true,
      automaticPresenceSimulation: true,
    },
  });
}

test("set up a passkey with a CLI code, sign out, and sign back in with it", async ({ page }) => {
  await addVirtualAuthenticator(page);
  const code = enrolmentCode();

  await page.goto("/canon");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.getByRole("button", { name: "Set up a passkey" }).click();
  await page.getByLabel("Set-up code").fill(code);
  await page.getByLabel("Name for this passkey").fill("FIX virtual key");
  await page.getByRole("button", { name: "Create passkey" }).click();
  await expect(page.getByText("Signed in as")).toBeVisible();

  const access = await (await page.request.get(`${API}/api/auth/canon-access`)).json();
  expect(access.identity).toBe("authenticated");
  expect(access.signed_in_with).toBe("passkey");

  // The code was used up.
  const reused = await page.request.post(`${API}/api/auth/passkey/register/options`, {
    data: { enrolment_code: code },
    headers: STUDIO_HEADERS,
  });
  expect(reused.status()).toBe(403);

  // Your passkeys and sessions.
  await page.getByRole("button", { name: "Passkeys & sessions" }).click();
  await expect(page.getByTestId("account-passkeys")).toContainText("FIX virtual key");
  await expect(page.getByTestId("account-sessions")).toContainText("this browser");
  await page.keyboard.press("Escape");

  // Sign out: the session ends on the server.
  page.on("dialog", (dialog) => void dialog.accept());
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect(page.getByRole("button", { name: "Sign in", exact: true })).toBeVisible();
  const after = await (await page.request.get(`${API}/api/auth/me`)).json();
  expect(after).toBeNull();

  // Sign back in with the passkey alone (no user name).
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.getByTestId("passkey-sign-in").click();
  await expect(page.getByText("Signed in as")).toBeVisible();
  const again = await (await page.request.get(`${API}/api/auth/canon-access`)).json();
  expect(again.identity).toBe("authenticated");
});

test("a wrong set-up code is refused and nothing is registered", async ({ page }) => {
  await addVirtualAuthenticator(page);
  await page.goto("/canon");
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.getByRole("button", { name: "Set up a passkey" }).click();
  await page.getByLabel("Set-up code").fill("AAAA-BBBB-CCCC");
  await page.getByRole("button", { name: "Create passkey" }).click();
  await expect(page.getByText(/set-up code is not valid/)).toBeVisible();
  await expect(page.getByText("Signed in as")).toHaveCount(0);
});
