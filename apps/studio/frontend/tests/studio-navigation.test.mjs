// Studio Navigation Consolidation: mapping and route tests.
// Run with: node --test tests/studio-navigation.test.mjs
// Loads the real TypeScript modules through Vite's own module loader
// (`vite` is already a declared devDependency), so the tests exercise
// the same code the app runs and need no extra package.
import { test, after } from "node:test";
import assert from "node:assert/strict";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { createServer } from "vite";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const vite = await createServer({
  root,
  configFile: false,
  logLevel: "silent",
  appType: "custom",
  server: { middlewareMode: true, hmr: false, watch: null },
});
after(() => vite.close());

const load = (entry) => vite.ssrLoadModule("/" + entry);

const spaces = await load("src/app/StudioSpaces.ts");
const registry = await load("src/app/StudioRegistry.ts");
const SECTIONS = registry.STUDIOS.map((s) => s.id);

test("all 24 registered sections exist", () => {
  assert.equal(SECTIONS.length, 24);
});

test("the space map is valid (exhaustive, single placement, defaults, cross-links)", () => {
  assert.deepEqual(spaces.validateSpaceMap(), []);
});

test("the rail has exactly five spaces, in order, Library last and secondary", () => {
  assert.deepEqual(spaces.SPACES.map((s) => s.id), ["home", "story", "characters-world", "production", "library"]);
  assert.equal(spaces.SPACES.at(-1).secondary, true);
  assert.equal(spaces.SPACES.filter((s) => s.secondary).length, 1);
});

test("every section has exactly one canonical location", () => {
  const seen = new Map();
  for (const space of spaces.SPACES) {
    for (const area of ["main", "settings"]) {
      for (const item of spaces.sectionsIn(space.id, area)) {
        assert.ok(!seen.has(item.section), `${item.section} listed twice`);
        seen.set(item.section, space.id);
      }
    }
  }
  assert.deepEqual([...seen.keys()].sort(), [...SECTIONS].sort());
});

test("Home opens Continue Creating first; then Mission Control and In Progress", () => {
  const home = spaces.SPACES.find((s) => s.id === "home");
  assert.equal(home.defaultSection, "production-center");
  assert.deepEqual(spaces.sectionsIn("home", "main").map((i) => i.section), ["production-center", "dashboard", "drafts"]);
  assert.deepEqual(spaces.sectionsIn("home", "main").map((i) => i.label), ["Continue Creating", "Mission Control", "In Progress"]);
});

test("the agreed mapping (spec revision 2, table 3)", () => {
  const expected = {
    home: { main: ["production-center", "dashboard", "drafts"], settings: [] },
    story: { main: ["stories", "scene-planning", "books"], settings: [] },
    "characters-world": { main: ["characters", "character-appearance", "world"], settings: [] },
    production: { main: ["artwork", "production", "animation", "reel", "assets"], settings: ["artwork-style", "composition-bible", "quality-profile", "generation"] },
    library: { main: ["canon", "relationships", "explorer", "diagnostics", "build"], settings: ["workspace"] },
  };
  for (const [space, areas] of Object.entries(expected)) {
    for (const [area, ids] of Object.entries(areas)) {
      assert.deepEqual(spaces.sectionsIn(space, area).map((i) => i.section), ids, `${space}/${area}`);
    }
  }
});

test("Character Appearance lives in Characters & World, with one cross-link from Production", () => {
  assert.equal(spaces.spaceOf("character-appearance").id, "characters-world");
  assert.deepEqual(spaces.crossLinksIn("production").map((l) => l.target), ["character-appearance"]);
  assert.equal(spaces.CROSS_LINKS.length, 1);
});

test("every section is at most two clicks from the rail", () => {
  for (const id of SECTIONS) {
    const space = spaces.spaceOf(id);
    // click 1: the space (opens its default); click 2: the item, if not the default
    const listed = [...spaces.sectionsIn(space.id, "main"), ...spaces.sectionsIn(space.id, "settings")].map((i) => i.section);
    assert.ok(space.defaultSection === id || listed.includes(id), id);
  }
});

test("validateSpaceMap catches a broken default and a self-pointing cross-link", () => {
  const home = spaces.SPACES.find((s) => s.id === "home");
  const original = home.defaultSection;
  home.defaultSection = "stories";
  assert.match(spaces.validateSpaceMap().join("\n"), /opens "stories", which lives elsewhere/);
  home.defaultSection = original;
  spaces.CROSS_LINKS.push({ space: "characters-world", target: "characters", label: "x" });
  assert.match(spaces.validateSpaceMap().join("\n"), /points into its own space/);
  spaces.CROSS_LINKS.pop();
  assert.deepEqual(spaces.validateSpaceMap(), []);
});

test("routes are unchanged: every /<section> and /task/<section> still resolves", async () => {
  globalThis.window ??= undefined;
  const router = await load("src/app/router.ts");
  for (const id of SECTIONS) {
    assert.deepEqual(router.resolveRoute(`/${id}`), { view: "studio", section: id }, `/${id}`);
    assert.deepEqual(router.resolveRoute(`/task/${id}`), { view: "task", section: id }, `/task/${id}`);
  }
  assert.deepEqual(router.resolveRoute("/"), { view: "frontdoor" });
  assert.deepEqual(router.resolveRoute("/universe"), { view: "cosmos" });
  assert.deepEqual(router.resolveRoute("/studio"), { view: "studio", section: "production-center" });
  assert.deepEqual(router.resolveRoute("/dashboard"), { view: "studio", section: "dashboard" });
});
