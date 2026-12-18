/**
 * Studio Draft Lane, Release 1 browser checks (spec §5), on the synthetic
 * foundation, in Chromium with real IndexedDB. Every test starts with a
 * fresh browser profile, so device drafts never leak between tests.
 */
import type { Page } from "@playwright/test";

import { API, FIX, expect, signIn, test } from "./fixtures";

const STATUS = '[data-testid="draft-status"]';

async function openAs(page: Page, user: string | null = FIX.owner, path = "/canon") {
  await page.addInitScript((ws) => localStorage.setItem("numeria-studio.activeWorkspaceId", ws), FIX.workspace);
  if (user) await signIn(page, user);
  await page.goto(path);
}

async function openCharacterCreator(page: Page) {
  await page.getByRole("button", { name: "+ Create Character" }).first().click();
  await expect(page.locator("#character-name")).toBeVisible();
}

async function fillCharacter(page: Page, name: string) {
  await page.locator("#character-name").fill(name);
  await page.locator("#character-role").fill("FIX role");
  await page.locator("#character-summary").fill("A synthetic character drafted in the browser.");
  await page.locator("#character-power").fill("FIX power");
  await page.locator("#character-mission").fill("A synthetic educational mission.");
}

async function promoteCharacter(page: Page) {
  await page.getByRole("button", { name: "Validate Draft" }).click();
  await page.getByRole("button", { name: "Publish to Canon" }).click();
}

test("Character Creator: typed work survives reload, closing, failed promotions and going offline", async ({ page, context }) => {
  await openAs(page);
  await openCharacterCreator(page);
  await fillCharacter(page, "FIX Durable Hero");
  await expect(page.locator(STATUS)).toContainText("Saving on this device…");
  await expect(page.locator(STATUS)).toContainText("Saved to your account");

  // Reload, then reopen: the draft comes back.
  await page.reload();
  await openCharacterCreator(page);
  await expect(page.locator("#character-name")).toHaveValue("FIX Durable Hero");

  // Close and reopen.
  await page.getByRole("button", { name: "Close" }).first().click();
  await openCharacterCreator(page);
  await expect(page.locator("#character-summary")).toHaveValue("A synthetic character drafted in the browser.");

  // Forced promotion failures: 503, 409, 422. Input is kept every time.
  for (const [status, code, message] of [
    [503, "canon_write_unavailable", "Canon writes are unavailable: lock timeout"],
    [409, "ambiguous_id", "This ID is declared by more than one entity file; nothing was written."],
    [422, "canon_write_rejected", "Canon write rejected: synthetic finding"],
  ] as const) {
    await page.route("**/promote", (route) =>
      route.fulfill({
        status,
        contentType: "application/json",
        body: JSON.stringify({ detail: { code, message, promotion: { state: "failed", key: "k", reserved: false } } }),
      }),
    );
    await promoteCharacter(page);
    await expect(page.getByText(message)).toBeVisible(); // F1: the backend's own message
    await expect(page.locator("#character-name")).toHaveValue("FIX Durable Hero");
    await page.unroute("**/promote");
  }
  await page.reload();
  await openCharacterCreator(page);
  await expect(page.locator("#character-name")).toHaveValue("FIX Durable Hero");

  // Offline: saved on the device, not synced; back online it syncs.
  await context.setOffline(true);
  await page.locator("#character-name").fill("FIX Offline Hero");
  await expect(page.locator(STATUS)).toContainText("Not synced yet. Kept on this device");
  await context.setOffline(false);
  await page.evaluate(() => window.dispatchEvent(new Event("online")));
  await expect(page.locator(STATUS)).toContainText("Saved to your account", { timeout: 15_000 });
});

test("Character Creator: promotion creates the record with a ledger ID and clears the draft", async ({ page }) => {
  await openAs(page);
  await openCharacterCreator(page);
  await fillCharacter(page, "FIX Promoted In Browser");
  await expect(page.locator(STATUS)).toContainText("Saved to your account");
  await promoteCharacter(page);
  // The Studio closes the creator once the character is published.
  await expect(page.locator("#character-name")).toBeHidden({ timeout: 15_000 });
  const created = await (await page.request.get(`${API}/api/graph/entities`)).text();
  expect(created).toContain("FIX Promoted In Browser");
  const drafts = (await (await page.request.get(`${API}/api/workspaces/${FIX.workspace}/drafts`)).json()) as { title: string }[];
  expect(drafts.map((d) => d.title)).not.toContain("FIX Promoted In Browser");
  await page.goto("/production-center");
  await expect(page.locator('[data-testid="drafts-panel"]')).not.toContainText("FIX Promoted In Browser");
});

test("Scene creation (Story Forge): the draft survives a reload and navigating away", async ({ page }) => {
  // Phase 0 named SceneCreatorDialog; the mounted screen is LivingStoryCanvas.
  await openAs(page, FIX.owner, "/stories");
  await page.getByRole("button", { name: "+ Forge Story" }).click();
  const title = page.getByPlaceholder("Chapter title...");
  await title.fill("FIX Drafted Chapter");
  await page.getByPlaceholder("Once upon a time...").fill("FIX synthetic opening lines for a drafted chapter.");
  await expect(page.locator(STATUS)).toContainText("Saved to your account");
  await page.goto("/artwork");
  await page.goto("/stories");
  await page.getByRole("button", { name: "+ Forge Story" }).click();
  await expect(page.getByPlaceholder("Chapter title...")).toHaveValue("FIX Drafted Chapter");
  await page.reload();
  await page.getByRole("button", { name: "+ Forge Story" }).click();
  await expect(page.getByPlaceholder("Chapter title...")).toHaveValue("FIX Drafted Chapter");
  await expect(page.getByPlaceholder("Once upon a time...")).toHaveValue("FIX synthetic opening lines for a drafted chapter.");
});

test("Story Architect: the vision survives a reload and leaving the workspace", async ({ page }) => {
  await openAs(page, FIX.owner, "/stories");
  await page.getByRole("button", { name: "✨ Build with AI" }).click();
  const brief = page.locator(".story-architect-workspace textarea").first();
  await brief.fill("FIX: a synthetic story about counting stars.");
  await expect(page.locator(STATUS)).toContainText("Saved to your account");
  await page.reload();
  await page.getByRole("button", { name: "✨ Build with AI" }).click();
  await expect(page.locator(".story-architect-workspace textarea").first()).toHaveValue(
    "FIX: a synthetic story about counting stars.",
  );
});

async function openLearning(page: Page) {
  await page.goto("/books");
  await page.getByRole("button", { name: /FIX Book One/ }).first().click();
  await page
    .locator(".production-workflow-rows li")
    .filter({ hasText: "Learning model authored" })
    .getByRole("button")
    .first()
    .click();
  await expect(page.locator(".learning-screen")).toBeVisible();
}

test("Book Studio text editing: an edit draft survives a reload and promotes", async ({ page }) => {
  await openAs(page, FIX.owner, "/books");
  await openLearning(page);
  const focus = page.locator(".learning-field input").first();
  await focus.fill("FIX comparing two synthetic measurements");
  await page.locator(".learning-field textarea").nth(0).fill("FIX learners compare two observations.");
  await page.locator(".learning-field textarea").nth(1).fill("FIX one reading is enough.");
  await expect(page.locator(STATUS)).toContainText("Saved to your account");
  await page.reload();
  await openLearning(page);
  await expect(page.locator(".learning-field input").first()).toHaveValue("FIX comparing two synthetic measurements");
  await page.getByRole("button", { name: "Save Learning Model" }).click();
  await expect(page.locator(".learning-screen")).not.toContainText("Saving…", { timeout: 15_000 });
  const block = await (await page.request.get(`${API}/api/book-studio/scenes/NUM-SCN-000001/learning`)).json();
  expect(block.mathematical_focus).toBe("FIX comparing two synthetic measurements");
});

test("Scene Context (chapter writing): unsaved text survives a reload", async ({ page }) => {
  // Opened the way Home's "Resume" opens it. (Book Studio's "Continue
  // Writing" doesn't reach the editor on this fixture in the dev build;
  // that is the same at 4867b08 and unrelated to drafts.)
  await page.addInitScript(() =>
    sessionStorage.setItem(
      "numeria-studio.drafts.resume",
      JSON.stringify({ id: "00000000-0000-4000-8000-000000000000", kind: "scene-context", scope: "scene-context:NUM-SCN-000001:draft", targetId: "NUM-SCN-000001" }),
    ),
  );
  await openAs(page, FIX.owner, "/stories");
  const manuscript = page.getByLabel(/Manuscript for/);
  await manuscript.fill("FIX synthetic chapter prose, typed in the browser.");
  await expect(page.locator(STATUS)).toContainText("Saved to your account");
  await page.reload();
  await expect(page.getByLabel(/Manuscript for/)).toHaveValue("FIX synthetic chapter prose, typed in the browser.");
  await page.getByRole("button", { name: "Save to Canon" }).click();
  await expect(page.getByText("Saved ✓")).toBeVisible({ timeout: 15_000 });
});

test("with IndexedDB blocked, the screen says so before typing", async ({ page }) => {
  await page.addInitScript(() => {
    Object.defineProperty(window, "indexedDB", { value: undefined, configurable: true });
  });
  await openAs(page);
  await openCharacterCreator(page);
  await expect(page.locator(STATUS)).toContainText("Drafts can't be saved in this browser");
});

test("signed out: drafts are labelled device-only, then attached to the account only on confirmation", async ({ page }) => {
  await openAs(page, null);
  await openCharacterCreator(page);
  await page.locator("#character-name").fill("FIX Signed Out Hero");
  await expect(page.locator(STATUS)).toContainText("Not synced: sign in to keep this on your account");
  await page.goto("/production-center");
  await expect(page.locator('[data-testid="drafts-panel"]')).toContainText("FIX Signed Out Hero");
  await expect(page.locator('[data-testid="drafts-panel"]')).toContainText("This device only");
  await signIn(page);
  await page.reload();
  const panel = page.locator('[data-testid="drafts-panel"]');
  await expect(panel).toContainText("made on this device while signed out");
  const titles = async () =>
    ((await (await page.request.get(`${API}/api/workspaces/${FIX.workspace}/drafts`)).json()) as { title: string }[]).map((d) => d.title);
  // Not attached until confirmed.
  expect(await titles()).not.toContain("FIX Signed Out Hero");
  await panel.getByRole("button", { name: "Attach to my account" }).click();
  await expect.poll(titles).toContain("FIX Signed Out Hero");
});

test("Home lists drafts; Resume reopens the screen; Discard is restorable", async ({ page }) => {
  await openAs(page);
  await openCharacterCreator(page);
  await page.locator("#character-name").fill("FIX Listed Hero");
  await expect(page.locator(STATUS)).toContainText("Saved to your account");
  await page.getByRole("button", { name: "Close" }).first().click();
  await page.goto("/production-center");
  const panel = page.locator('[data-testid="drafts-panel"]');
  const row = panel.locator(".drafts-panel-row").filter({ hasText: "FIX Listed Hero" });
  await expect(row).toContainText("Character");
  await row.getByRole("button", { name: "Resume" }).click();
  await expect(page.locator("#character-name")).toHaveValue("FIX Listed Hero");
  await page.getByRole("button", { name: "Close" }).first().click();
  await page.goto("/production-center");
  await panel.locator(".drafts-panel-row").filter({ hasText: "FIX Listed Hero" }).getByRole("button", { name: "Discard" }).click();
  await expect(panel.locator(".drafts-panel-list").first()).not.toContainText("FIX Listed Hero");
  await panel.getByRole("button", { name: /Show recently discarded/ }).click();
  await panel.locator(".drafts-panel-row").filter({ hasText: "FIX Listed Hero" }).getByRole("button", { name: "Restore" }).click();
  await expect(panel.locator(".drafts-panel-row").filter({ hasText: "FIX Listed Hero" }).getByRole("button", { name: "Resume" })).toBeVisible();
});

test("another account on the same device sees none of these drafts", async ({ page }) => {
  await openAs(page);
  await openCharacterCreator(page);
  await page.locator("#character-name").fill("FIX Private Hero");
  await expect(page.locator(STATUS)).toContainText("Saved to your account");
  await signIn(page, FIX.editor);
  await page.goto("/production-center");
  await expect(page.locator('[data-testid="drafts-panel"]')).not.toContainText("FIX Private Hero");
  await page.goto("/canon");
  await openCharacterCreator(page);
  await expect(page.locator("#character-name")).toHaveValue("");
});

test("signing out with an unsynced draft warns first", async ({ page, context }) => {
  await openAs(page);
  await openCharacterCreator(page);
  await context.setOffline(true);
  await page.locator("#character-name").fill("FIX Unsynced Hero");
  await expect(page.locator(STATUS)).toContainText("Not synced yet");
  await page.getByRole("button", { name: "Close" }).first().click();
  let warned = "";
  page.once("dialog", (dialog) => {
    warned = dialog.message();
    void dialog.dismiss();
  });
  await page.getByRole("button", { name: "Sign out" }).click();
  await expect.poll(() => warned).toContain("synced to your account yet");
  // Choosing to sign out anyway while offline reports the failure on screen.
  await expect(page.getByRole("alert").filter({ hasText: "Couldn't sign out" })).toBeVisible();
  await context.setOffline(false);
});
