// Canon Write Access Hardening C3: every Studio control that can trigger a
// Canon write is disabled while access is loading or when the session lacks
// the route's capability. This static check fails the build when a screen
// calls a Canon-writing API function from a control that isn't gated, or
// gates it with a capability the backend route doesn't use.
//
// "Canon-writing API functions" are the `src/api` functions that send a
// POST/PUT/PATCH/DELETE to a route the backend's route registry
// (apps/studio/backend/app/core/route_registry.py) lists as Canon-writing,
// plus draft promotion (`lane.promote`). Run with:
//   node --test tests/write-controls.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync, statSync } from "node:fs";
import { dirname, join, relative } from "node:path";
import { fileURLToPath } from "node:url";

const FRONTEND = join(dirname(fileURLToPath(import.meta.url)), "..");
const SRC = join(FRONTEND, "src");
const REGISTRY = join(FRONTEND, "..", "backend", "app", "core", "route_registry.py");

function walk(dir, out = []) {
  for (const name of readdirSync(dir)) {
    const full = join(dir, name);
    if (statSync(full).isDirectory()) walk(full, out);
    else out.push(full);
  }
  return out;
}

// -- the backend's Canon-writing routes and their capabilities --------------
const routes = [];
for (const line of readFileSync(REGISTRY, "utf8").split("\n")) {
  const m = line.match(/^\s*CanonRoute\(\d+, '(\w+)', '([^']+)', (MEMBERSHIP_DELEGATED|'[^']+'),/);
  if (!m) continue;
  const capability = m[3] === "MEMBERSHIP_DELEGATED" ? "members.manage" : m[3].slice(1, -1);
  const pattern = new RegExp("^" + m[2].replace(/\{[^}]+\}/g, "X") + "$");
  routes.push({ method: m[1], pattern, capability });
}

// -- src/api functions that send a write to one of those routes -------------
const MUTATING = /method:\s*"(POST|PUT|PATCH|DELETE)"/;
const canonFns = new Map(); // name -> capability
const apiFiles = [...walk(join(SRC, "api")).filter((f) => f.endsWith(".ts")), join(SRC, "api.ts")];
for (const file of apiFiles) {
  const src = readFileSync(file, "utf8");
  const starts = [...src.matchAll(/(?:export )?(?:async )?function (\w+)\s*(?:<[^>]*>)?\s*\(/g)];
  const bodies = new Map();
  starts.forEach((m, i) => bodies.set(m[1], src.slice(m.index, i + 1 < starts.length ? starts[i + 1].index : src.length)));
  const writers = new Set([...bodies].filter(([, body]) => MUTATING.test(body)).map(([name]) => name));
  let grew = true;
  while (grew) {
    grew = false;
    for (const [name, body] of bodies) {
      if (writers.has(name)) continue;
      if ([...writers].some((w) => new RegExp(`\\b${w}\\s*(<[^>]*>)?\\(`).test(body))) {
        writers.add(name);
        grew = true;
      }
    }
  }
  for (const name of writers) {
    if (!new RegExp(`export (?:async )?function ${name}\\b`).test(src)) continue;
    const path = (bodies.get(name).match(/`[^`]*?(\/api\/[^`?]*)/) || bodies.get(name).match(/"(\/api\/[^"]+)"/) || [])[1];
    if (!path) continue;
    const normalized = path.replace(/\$\{[^}]+\}/g, "X");
    const route = routes.find((r) => r.pattern.test(normalized));
    if (route) canonFns.set(name, route.capability);
  }
}

// -- every call from a screen sits behind a gated control --------------------
const GATED_CHILDREN = [
  "ArtworkTakeGallery",
  "ArtworkTakePreview",
  "QualityStatusPanel",
  "IdentityStatusPanel",
  "PublishTakeDialog",
  "PublishedArtworkCard",
  "ArtworkTakeComparison",
  "BookCompletionCelebration",
];

function openingTag(src, start, nameLength) {
  let i = start + 1 + nameLength;
  let depth = 0;
  while (i < src.length) {
    const ch = src[i];
    if (ch === "{") depth += 1;
    else if (ch === "}") depth -= 1;
    else if (ch === ">" && depth === 0) break;
    i += 1;
  }
  return src.slice(start, i + 1);
}

function gatedTags(src) {
  const tags = [];
  const gate = /<(Button|NativeWriteButton|input|select)\b/g;
  for (const m of src.matchAll(gate)) {
    const tag = openingTag(src, m.index, m[1].length);
    const requires = tag.match(/\brequires=(?:"([^"]+)"|\{\[([^\]]+)\]\})/);
    const control = tag.match(/\{\.\.\.writeAccess\.control\("([^"]+)"/);
    if (!requires && !control) continue;
    const caps = requires
      ? (requires[1] ? [requires[1]] : requires[2].split(",").map((c) => c.trim().replace(/"/g, "")))
      : [control[1]];
    const line = src.slice(0, m.index).split("\n").length;
    tags.push({ tag, caps, line, endLine: line + tag.split("\n").length - 1 });
  }
  for (const name of GATED_CHILDREN) {
    for (const m of src.matchAll(new RegExp(`<${name}\\b`, "g"))) {
      const tag = openingTag(src, m.index, name.length);
      const line = src.slice(0, m.index).split("\n").length;
      tags.push({ tag, caps: null, line, endLine: line + tag.split("\n").length - 1 });
    }
  }
  return tags;
}

const HANDLER = /(?:(?:async\s+)?function\s+(\w+)\s*\(|const\s+(\w+)\s*=\s*(?:useCallback\(\s*)?(?:async\s*)?(?:\([^)]*\)|\w+)\s*(?::\s*[^=]+?)?=>)/g;

function findings() {
  const problems = [];
  let calls = 0;
  // Capabilities each handler can need. A dispatching handler (approve /
  // reject / publish by argument) needs several; each control calling it
  // must then require at least one of them, and nothing outside them.
  const checks = [];
  for (const file of walk(SRC).filter((f) => f.endsWith(".tsx"))) {
    const src = readFileSync(file, "utf8");
    const lines = src.split("\n");
    const tags = gatedTags(src);
    lines.forEach((text, index) => {
      const trimmed = text.trim();
      if (trimmed.startsWith("//") || trimmed.startsWith("*") || trimmed.startsWith("/*")) return;
      const called = [];
      if (/\blane\.promote\(/.test(text)) called.push(["lane.promote", "canon.write"]);
      for (const [fn, capability] of canonFns) {
        if (new RegExp(`\\b${fn}\\s*\\(`).test(text)) called.push([fn, capability]);
      }
      for (const [fn, capability] of called) {
        calls += 1;
        const line = index + 1;
        const before = lines.slice(0, line).join("\n");
        const handlers = [...before.matchAll(HANDLER)];
        const last = handlers.at(-1);
        const handler = last ? last[1] || last[2] : null;
        const covering = tags.filter(
          (t) => (line >= t.line && line <= t.endLine) || (handler && new RegExp(`\\b${handler}\\b`).test(t.tag)),
        );
        const where = `${relative(FRONTEND, file)}:${line} ${fn}()`;
        if (covering.length === 0) {
          problems.push(`${where} is reachable from a control that isn't gated (requires=...)`);
          continue;
        }
        for (const t of covering) {
          if (t.caps) checks.push({ file, handler, line, capability, control: t, where });
        }
      }
    });
  }
  const byControl = new Map();
  for (const c of checks) {
    const key = `${c.file}:${c.control.line}:${c.handler}`;
    if (!byControl.has(key)) byControl.set(key, { control: c.control, needed: new Set(), where: c.where, file: c.file });
    byControl.get(key).needed.add(c.capability);
  }
  for (const { control, needed, file } of byControl.values()) {
    const at = `${relative(FRONTEND, file)}:${control.line}`;
    const extra = control.caps.filter((cap) => !needed.has(cap));
    if (extra.length) problems.push(`${at} requires ${extra.join(", ")}, which nothing it triggers needs`);
    if (needed.size === 1 && !control.caps.includes([...needed][0])) {
      problems.push(`${at} triggers a write needing ${[...needed][0]} but requires ${control.caps.join(", ")}`);
    }
  }
  return { problems, calls };
}

test("the Canon-writing API functions are found", () => {
  // Sanity: the scan must keep seeing the Studio's write surface.
  assert.ok(canonFns.size >= 60, `only ${canonFns.size} Canon-writing API functions found`);
  for (const name of ["approveArtworkTake", "publishArtworkTake", "releaseProduction", "addMember", "createCharacterDna"]) {
    assert.ok(canonFns.has(name), name);
  }
  assert.equal(canonFns.get("publishArtworkTake"), "media.publish");
  assert.equal(canonFns.get("approveArtworkTake"), "media.approve");
  assert.equal(canonFns.get("generateForTarget"), "media.generate");
  assert.equal(canonFns.get("transferOwnership"), "members.manage");
});

test("every control that can trigger a Canon write is gated with the route's capability", () => {
  const { problems, calls } = findings();
  assert.ok(calls >= 90, `only ${calls} Canon-write call sites found`);
  assert.deepEqual(problems, []);
});
