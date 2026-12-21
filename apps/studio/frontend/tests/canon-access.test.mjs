// Canon Write Access Hardening A3 and C3: the Studio sends what the backend
// requires, and says when the session can't make changes.
// Run with: node --test tests/canon-access.test.mjs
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

const { installStudioFetch, isStudioApiUrl, STUDIO_REQUEST_HEADER } = await vite.ssrLoadModule("/src/api/studioFetch.ts");
const { canonAccessNotice } = await vite.ssrLoadModule("/src/api/canonAccess.ts");
const { extractErrorMessage } = await vite.ssrLoadModule("/src/api/httpError.ts");
const { writeBlockedReason } = await vite.ssrLoadModule("/src/api/writeGate.ts");

const API = "http://127.0.0.1:8001";

function recordingTarget() {
  const calls = [];
  return {
    calls,
    fetch: async (input, init) => {
      calls.push({ input, init });
      return new Response("{}");
    },
  };
}

test("requests to the Studio backend carry the header and the session cookie", async () => {
  const target = recordingTarget();
  installStudioFetch(target, API);
  await target.fetch(`${API}/api/creator/characters/publish`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: "{}",
  });
  const { init } = target.calls[0];
  assert.equal(new Headers(init.headers).get(STUDIO_REQUEST_HEADER), "1");
  assert.equal(new Headers(init.headers).get("Content-Type"), "application/json");
  assert.equal(init.credentials, "include");
  assert.equal(init.method, "POST");
});

test("an explicit credentials choice is kept", async () => {
  const target = recordingTarget();
  installStudioFetch(target, API);
  await target.fetch(`${API}/api/graph/summary`, { credentials: "omit" });
  assert.equal(target.calls[0].init.credentials, "omit");
  assert.equal(new Headers(target.calls[0].init.headers).get(STUDIO_REQUEST_HEADER), "1");
});

test("requests to anywhere else are left alone", async () => {
  const target = recordingTarget();
  installStudioFetch(target, API);
  const init = { method: "GET" };
  await target.fetch("https://example.org/x", init);
  assert.equal(target.calls[0].init, init);
  assert.equal(isStudioApiUrl("http://127.0.0.1:9999/api", API), false);
  assert.equal(isStudioApiUrl(`${API}/api/x`, API), true);
});

test("installing twice wraps once", async () => {
  const target = recordingTarget();
  installStudioFetch(target, API);
  const wrapped = target.fetch;
  installStudioFetch(target, API);
  assert.equal(target.fetch, wrapped);
});

test("the access notice says what the session can't do", () => {
  const base = { ready: true, governing_workspace: "NUM-WS-000001", identity: "local-unverified" };
  assert.equal(canonAccessNotice({ ...base, signed_in: false, capabilities: [], identity: null }), "Sign in to make changes.");
  assert.equal(
    canonAccessNotice({ ...base, signed_in: true, capabilities: [] }),
    "You don't have permission to make changes in this workspace.",
  );
  assert.match(canonAccessNotice({ ...base, signed_in: true, capabilities: ["media.approve"] }), /don't have permission to change Canon/);
  assert.match(canonAccessNotice({ ...base, signed_in: true, ready: false, capabilities: [] }), /Canon access is set up/);
  assert.equal(canonAccessNotice({ ...base, signed_in: true, capabilities: ["canon.write"] }), null);
  assert.equal(canonAccessNotice(null), null);
});

test("guard and cross-site refusals show their own message", () => {
  const res = (status, statusText) => ({ status, statusText });
  assert.equal(
    extractErrorMessage({ detail: { code: "sign_in_required", message: "Sign in to make changes." } }, res(401, "Unauthorized")),
    "Sign in to make changes.",
  );
  assert.equal(
    extractErrorMessage(
      { detail: { code: "permission_denied", capability: "canon.write", message: "You don't have permission to change Canon." } },
      res(403, "Forbidden"),
    ),
    "You don't have permission to change Canon.",
  );
  assert.match(
    extractErrorMessage({ detail: { code: "cross_site_refused", message: "Write requests must send the X-Numeria-Request header." } }, res(403, "Forbidden")),
    /X-Numeria-Request/,
  );
});


test("a write control is blocked while loading, when unavailable, and without the capability", () => {
  const owner = {
    signed_in: true, ready: true, governing_workspace: "NUM-WS-000001", identity: "local-unverified",
    capabilities: ["canon.write", "media.generate", "media.approve", "media.publish", "members.manage"],
  };
  assert.equal(writeBlockedReason(owner, "loading", "canon.write"), "Checking what you can change…");
  assert.match(writeBlockedReason(null, "unavailable", "canon.write"), /Couldn't check/);
  assert.equal(writeBlockedReason({ ...owner, signed_in: false, capabilities: [] }, "ready", "canon.write"), "Sign in to make changes.");
  assert.match(writeBlockedReason({ ...owner, ready: false, capabilities: [] }, "ready", "canon.write"), /Canon access is set up/);
  const reviewer = { ...owner, capabilities: ["media.approve"] };
  assert.equal(writeBlockedReason(reviewer, "ready", "media.approve"), null);
  assert.equal(writeBlockedReason(reviewer, "ready", "media.publish"), "You don't have permission to publish or release.");
  assert.equal(writeBlockedReason(reviewer, "ready", "canon.write"), "You don't have permission to change Canon.");
  for (const capability of owner.capabilities) assert.equal(writeBlockedReason(owner, "ready", capability), null);
});
