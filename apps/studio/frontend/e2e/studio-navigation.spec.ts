/**
 * Studio Navigation Consolidation browser checks, on the synthetic
 * foundation. Uses the Playwright setup (`playwright.config.ts`,
 * `e2e/fixtures.ts`) added by the Canon Write Integrity change; this
 * file runs once both changes are on the same branch.
 */
import { expect, test } from "./fixtures";

const RAIL = 'nav[aria-label="Studio spaces"]';
const SUB = "nav.space-navigation";

const SPACES: Record<string, string[]> = {
  home: ["production-center", "dashboard", "drafts"],
  story: ["stories", "scene-planning", "books"],
  "characters-world": ["characters", "character-appearance", "world"],
  production: ["artwork", "production", "animation", "reel", "assets", "artwork-style", "composition-bible", "quality-profile", "generation"],
  library: ["canon", "relationships", "explorer", "diagnostics", "build", "workspace"],
};

test("the main rail shows exactly the five spaces", async ({ page }) => {
  await page.goto("/studio");
  await expect(page.locator(`${RAIL} button strong`)).toHaveText([
    "Home",
    "Story",
    "Characters & World",
    "Production",
    "Library",
  ]);
});

test("/studio opens Continue Creating in Home", async ({ page }) => {
  await page.goto("/studio");
  await expect(page).toHaveURL(/\/production-center$/);
  await expect(page.locator(`${RAIL} [aria-current="page"]`)).toHaveAttribute("data-space", "home");
  await expect(page.locator(`${SUB} [aria-current="page"]`)).toHaveAttribute("data-section", "production-center");
});

for (const [space, sections] of Object.entries(SPACES)) {
  test(`old links into ${space} still open, inside their space`, async ({ page }) => {
    for (const section of sections) {
      await page.goto(`/${section}`);
      // The Workspace screen mirrors its selection into the URL hash
      // (#workspace...) once a Workspace record exists; the path is what matters.
      await expect(page).toHaveURL(new RegExp(`/${section}(#.*)?$`));
      await expect(page.locator(`${RAIL} [aria-current="page"]`)).toHaveAttribute("data-space", space);
      await expect(page.locator(`${SUB} [aria-current="page"]`)).toHaveAttribute("data-section", section);
    }
  });
}

test("Appearance opens from Production but lives in Characters & World", async ({ page }) => {
  await page.goto("/artwork");
  await page.locator(`${SUB} [data-cross-link="character-appearance"]`).click();
  await expect(page).toHaveURL(/\/character-appearance$/);
  await expect(page.locator(`${RAIL} [aria-current="page"]`)).toHaveAttribute("data-space", "characters-world");
});

test("routes outside the rail are unchanged", async ({ page }) => {
  for (const path of ["/", "/universe", "/task/artwork"]) {
    await page.goto(path);
    await expect(page.locator(RAIL)).toHaveCount(0);
  }
});

test("Recently visited lives within Home, and Home's items stay separate screens", async ({ page }) => {
  for (const path of ["/stories", "/artwork"]) {
    await page.goto(path);
    await expect(page.locator(SUB)).toBeVisible();
    await expect(page.locator(".space-navigation-recents")).toHaveCount(0);
  }
  await page.locator(`${RAIL} [data-space="home"]`).click();
  await expect(page).toHaveURL(/\/production-center$/);
  await expect(page.locator(".production-center-page").first()).toBeVisible();
  await expect(page.locator('.space-navigation-recents[aria-label="Recently visited"] button')).toHaveText(["Art Department", "Story Forge"]);
  await expect(page.locator(`${RAIL} button`)).toHaveCount(5);
  await page.locator(`${SUB} [data-section="dashboard"]`).click();
  await expect(page).toHaveURL(/\/dashboard$/);
  await expect(page.locator(".production-center-page")).toHaveCount(0);
});
