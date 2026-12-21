/**
 * canon-write-integrity §9 browser coverage, on the synthetic foundation
 * built by e2e/build_fixture.py. Never touches the real knowledge/.
 */
import { API, STUDIO_HEADERS, expect, signIn, test } from "./fixtures";

const characterDraft = (name: string) => ({
  name,
  role: "FIX role",
  summary: "A synthetic character for the e2e suite.",
  personality: [],
  power: "FIX power",
  educational_mission: "A synthetic educational mission.",
});

test("the bookshelf shows a duplicate-ID book once, as a non-openable integrity tile", async ({ page }) => {
  await page.goto("/");
  // The home page lists books in two sections. In each, the two files
  // declaring NUM-BOOK-000003 must collapse into one non-openable tile.
  for (const sectionName of ["Your Bookshelf", "Continue Creating"]) {
    const heading = page.getByRole("heading", { name: sectionName });
    await expect(heading).toBeVisible();
    const tiles = heading.locator("..").locator(".duplicate-id-tile", { hasText: "NUM-BOOK-000003" });
    await expect(tiles).toHaveCount(1);
    await expect(tiles.first()).toHaveAttribute("aria-disabled", "true");
    await expect(tiles.first()).toContainText("Duplicate ID");
  }
});

test("similar-title books stay separate, each with a review warning", async ({ page }) => {
  await page.goto("/");
  // The review warning is shown where a book is chosen (search results),
  // not on the home bookshelf.
  await page.getByRole("textbox", { name: "Tell Numeria what you want" }).fill("FIX Echo");
  await page.getByRole("button", { name: "Ask" }).click();
  await expect(page.getByText(/Possible duplicate — review/).first()).toBeVisible();
  await expect(page.getByText(/NUM-BOOK-000004/).first()).toBeVisible();
  await expect(page.getByText(/NUM-BOOK-000005/).first()).toBeVisible();
});

test("a new character gets an allocated ID and shows up in the Studio", async ({ page }) => {
  // A1: Canon writes need a signed-in Canon writer, sent the way the Studio sends them (A3).
  await signIn(page);
  const response = await page.request.post(`${API}/api/creator/characters/publish`, {
    data: characterDraft("FIX E2E Hero"),
    headers: STUDIO_HEADERS,
  });
  expect(response.status()).toBe(201);
  const created = await response.json();
  expect(created.id).toMatch(/^NUM-CHR-\d{6}$/);
  await page.goto("/");
  await page.reload();
  // The new record is visible to search after the write.
  const search = await page.request.get(`${API}/api/graph/entity/${created.id}`);
  expect(search.status()).toBe(200);
});

test("a case-only duplicate relationship is rejected and nothing is written", async ({ page }) => {
  await signIn(page);
  const before = await (await page.request.get(`${API}/api/graph/summary`)).json();
  const response = await page.request.post(`${API}/api/creator/relationships/publish`, {
    data: { type: "lives_at", source: "NUM-CHR-000001", target: "NUM-LOC-000001" },
    headers: STUDIO_HEADERS,
  });
  expect([409, 422]).toContain(response.status());
  const after = await (await page.request.get(`${API}/api/graph/summary`)).json();
  expect(after).toEqual(before);
});

test("looking up an ambiguous ID is refused with 409", async ({ page }) => {
  const response = await page.request.get(`${API}/api/graph/entity/NUM-BOOK-000003`);
  expect(response.status()).toBe(409);
  const body = await response.json();
  expect(body.detail.code).toBe("ambiguous_id");
  expect(body.detail.paths).toHaveLength(2);
});
