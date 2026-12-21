/**
 * Canon Write Access Hardening C3: write controls are disabled -- with the
 * reason as their tooltip -- while access is still loading and whenever
 * the session lacks the capability, across the affected screens; they're
 * usable for a session that has it. Synthetic foundation only.
 */
import type { Page, Route } from "@playwright/test";

import { FIX, expect, signIn, test } from "./fixtures";

async function openAs(page: Page, user: string | null, path: string) {
  await page.addInitScript((ws) => localStorage.setItem("numeria-studio.activeWorkspaceId", ws), FIX.workspace);
  if (user) await signIn(page, user);
  await page.goto(path);
}

async function characterPublishButton(page: Page) {
  await page.getByRole("button", { name: "+ Create Character" }).first().click();
  await expect(page.locator("#character-name")).toBeVisible();
  await page.locator("#character-name").fill("FIX Gated Hero");
  await page.locator("#character-role").fill("FIX role");
  await page.locator("#character-summary").fill("A synthetic character for the write-control checks.");
  await page.locator("#character-power").fill("FIX power");
  await page.locator("#character-mission").fill("A synthetic educational mission.");
  await page.getByRole("button", { name: "Validate Draft" }).click();
  return page.getByRole("button", { name: "Publish to Canon" });
}

/** Chapter writing (Scene Context), opened the way Home's "Resume" opens
 * it, so it doesn't depend on what earlier tests have already saved. */
async function chapterSaveButton(page: Page) {
  await page.evaluate(() =>
    sessionStorage.setItem(
      "numeria-studio.drafts.resume",
      JSON.stringify({
        id: "00000000-0000-4000-8000-0000000000c3",
        kind: "scene-context",
        scope: "scene-context:NUM-SCN-000001:draft",
        targetId: "NUM-SCN-000001",
      }),
    ),
  );
  await page.goto("/stories");
  await page.getByLabel(/Manuscript for/).fill("FIX synthetic prose for the write-control checks.");
  return page.getByRole("button", { name: "Save to Canon" });
}

async function membersControls(page: Page) {
  await page.goto("/workspace");
  const add = page.getByRole("button", { name: "Add member" }).first();
  await expect(add).toBeVisible();
  return add;
}

test("signed out: Canon write controls are disabled and say why", async ({ page }) => {
  await openAs(page, null, "/canon");
  const publish = await characterPublishButton(page);
  await expect(publish).toBeDisabled();
  await expect(publish).toHaveAttribute("title", "Sign in to make changes.");
  await expect(publish).toHaveAttribute("data-requires", "canon.write");
  // Validation isn't a Canon write, so it stays usable.
  await expect(page.getByRole("button", { name: "Validate Draft" })).toBeEnabled();
});

test("a viewer can't use write controls on any of these screens", async ({ page }) => {
  await openAs(page, FIX.viewer, "/canon");
  const publish = await characterPublishButton(page);
  await expect(publish).toBeDisabled();
  await expect(publish).toHaveAttribute("title", "You don't have permission to change Canon.");

  const save = await chapterSaveButton(page);
  await expect(save).toBeDisabled();
  await expect(save).toHaveAttribute("title", "You don't have permission to change Canon.");

  const add = await membersControls(page);
  await expect(add).toBeDisabled();
  await expect(add).toHaveAttribute("title", "You don't have permission to manage workspace members.");

  await expect(page.getByTestId("canon-access-notice")).toHaveText(
    "You don't have permission to make changes in this workspace.",
  );
});

test("while access is still loading, write controls stay disabled; then the owner can use them", async ({ page }) => {
  let release: () => void = () => {};
  const held = new Promise<void>((resolve) => {
    release = resolve;
  });
  await page.route("**/api/auth/canon-access", async (route: Route) => {
    await held;
    await route.continue();
  });
  await openAs(page, FIX.owner, "/canon");
  const publish = await characterPublishButton(page);
  await expect(publish).toBeDisabled();
  await expect(publish).toHaveAttribute("title", "Checking what you can change…");

  release();
  await expect(publish).toBeEnabled();
  await expect(publish).not.toHaveAttribute("title", /./);
});

test("the owner can use write controls across these screens", async ({ page }) => {
  await openAs(page, FIX.owner, "/canon");
  await expect(await characterPublishButton(page)).toBeEnabled();
  await page.getByRole("button", { name: "Close" }).first().click();
  await expect(await chapterSaveButton(page)).toBeEnabled();
  await expect(await membersControls(page)).toBeEnabled();
});

test("an editor can change Canon but not manage members", async ({ page }) => {
  await openAs(page, FIX.editor, "/canon");
  await expect(await characterPublishButton(page)).toBeEnabled();
  await page.getByRole("button", { name: "Close" }).first().click();
  const add = await membersControls(page);
  await expect(add).toBeDisabled();
  await expect(add).toHaveAttribute("title", "You don't have permission to manage workspace members.");
});
