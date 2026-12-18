// Studio Draft Lane: the device + sync engine (spec §4.2-4.11).
// Run with: node --test tests/draft-lane.test.mjs
// The real engine module, on an in-memory store and a fake draft API.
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

const { DraftLane } = await vite.ssrLoadModule("/src/drafts/draftLane.ts");
const { MemoryBackend, SIGNED_OUT } = await vite.ssrLoadModule("/src/drafts/deviceStore.ts");
const { DraftApiError } = await vite.ssrLoadModule("/src/api/drafts.ts");

const WS = "NUM-WS-000001";
const USER = "NUM-USR-000001";
const tick = () => new Promise((r) => setTimeout(r, 5));

/** A fake server: applied revision keys, server revisions, promotions. */
function fakeApi(overrides = {}) {
  const calls = [];
  const drafts = new Map();
  const api = {
    calls,
    drafts,
    async sync(ws, id, body) {
      calls.push({ op: "sync", id, body: structuredClone(body) });
      const draft = drafts.get(id) ?? { revision: 0, keys: new Set(), content: null };
      const key = JSON.stringify(body.revision_key);
      if (draft.keys.has(key)) return { server_revision: draft.revision, deduplicated: true };
      if (body.base_server_revision !== draft.revision) {
        throw new DraftApiError("conflict", 409, { code: "sync_conflict" });
      }
      draft.revision += 1;
      draft.keys.add(key);
      draft.content = body.content;
      drafts.set(id, draft);
      return { server_revision: draft.revision, deduplicated: false };
    },
    async get(ws, id) {
      const d = drafts.get(id);
      return { id, kind: "character", title: "server", content: d.content, server_revision: d.revision, target: null, updated_at: new Date().toISOString(), created_at: "", discarded_at: null, promotion: null, content_sha256: "" };
    },
    async list() { return []; },
    async base(ws, canonId) { return { canon_id: canonId, base_sha256: "a".repeat(64) }; },
    async promote(ws, id, key, revision) {
      calls.push({ op: "promote", id, key, revision });
      return { state: "committed", key, canon_ids: ["NUM-CHR-000009"], records: [], result: { id: "NUM-CHR-000009" }, replayed: false };
    },
    async outcome(ws, id, key) {
      calls.push({ op: "outcome", id, key });
      return { state: "not_started", key };
    },
    async discard() { return {}; },
    async restore() { return {}; },
    ...overrides,
  };
  return api;
}

async function newDraft(lane, account = USER, workspace = WS) {
  return lane.create({ account, workspace, kind: "character", scope: "character-creator", title: "Ada", content: { name: "Ada" } });
}

async function settle(lane, id) {
  for (let i = 0; i < 20; i += 1) {
    await tick();
    await lane.syncNow(id);
  }
}

test("a signed-out draft stays on the device and never calls the server", async () => {
  const api = fakeApi();
  const lane = new DraftLane(new MemoryBackend(), api);
  const draft = await newDraft(lane, SIGNED_OUT, null);
  await lane.save(draft.id, { content: { name: "Ada 2" } });
  await settle(lane, draft.id);
  assert.equal(api.calls.length, 0);
  const stored = await lane.get(draft.id);
  assert.equal(stored.syncState, "device-only");
  assert.equal(stored.deviceRevision, 2);
  await assert.rejects(lane.promote(draft.id), /Sign in to promote/);
});

test("saves sync with a revision key and the base server revision", async () => {
  const api = fakeApi();
  const lane = new DraftLane(new MemoryBackend(), api);
  const draft = await newDraft(lane);
  await settle(lane, draft.id);
  await lane.save(draft.id, { content: { name: "Ada B" } });
  await settle(lane, draft.id);
  const syncs = api.calls.filter((c) => c.op === "sync");
  assert.equal(syncs.length, 2);
  assert.equal(syncs[0].body.base_server_revision, 0);
  assert.equal(syncs[1].body.base_server_revision, 1);
  assert.equal(syncs[1].body.revision_key.device_revision, 2);
  assert.match(syncs[1].body.revision_key.content_sha256, /^[0-9a-f]{64}$/);
  const stored = await lane.get(draft.id);
  assert.equal(stored.syncState, "synced");
  assert.equal(stored.serverRevision, 2);
});

test("a sync whose response was lost is retried with the same key and deduplicated", async () => {
  const base = fakeApi();
  let failOnce = true;
  const api = {
    ...base,
    async sync(ws, id, body) {
      const result = await base.sync(ws, id, body); // the server applied it...
      if (failOnce) {
        failOnce = false;
        throw new TypeError("Failed to fetch"); // ...but the response was lost
      }
      return result;
    },
  };
  const lane = new DraftLane(new MemoryBackend(), api);
  const draft = await newDraft(lane);
  await lane.syncNow(draft.id);
  assert.equal((await lane.get(draft.id)).lastSyncFailed, true);
  await lane.syncNow(draft.id); // the retry (normally after the backoff)
  const syncs = base.calls.filter((c) => c.op === "sync");
  assert.deepEqual(syncs[0].body.revision_key, syncs[1].body.revision_key);
  const stored = await lane.get(draft.id);
  assert.equal(stored.syncState, "synced");
  assert.equal(stored.serverRevision, 1);
  assert.equal(base.drafts.size, 1); // still one draft on the server
});

test("a sync conflict keeps both versions as separate drafts", async () => {
  const api = fakeApi();
  const backend = new MemoryBackend();
  const lane = new DraftLane(backend, api);
  const draft = await newDraft(lane);
  await settle(lane, draft.id);
  // Another device moves the account copy on.
  api.drafts.get(draft.id).revision = 5;
  api.drafts.get(draft.id).content = { name: "From the tablet" };
  const redirects = [];
  lane.subscribe((event) => event.type === "redirect" && redirects.push(event));
  await lane.save(draft.id, { content: { name: "From the laptop" } });
  await settle(lane, draft.id);
  assert.equal(redirects.length, 1);
  const original = await lane.get(draft.id);
  const copy = await lane.get(redirects[0].to);
  assert.deepEqual(original.content, { name: "From the tablet" });
  assert.deepEqual(copy.content, { name: "From the laptop" });
  assert.match(copy.title, /this device/);
  await settle(lane, copy.id);
  assert.equal((await lane.get(copy.id)).syncState, "synced");
});

for (const [status, state] of [[401, "signin-needed"], [403, "no-access"], [404, "no-access"], [413, "too-large"]]) {
  test(`a ${status} stops syncing (${state}) without a retry loop`, async () => {
    const api = fakeApi({
      async sync(ws, id, body) {
        api.calls.push({ op: "sync" });
        throw new DraftApiError("no", status, { code: "x" });
      },
    });
    const lane = new DraftLane(new MemoryBackend(), api);
    const draft = await newDraft(lane);
    await settle(lane, draft.id);
    assert.equal((await lane.get(draft.id)).syncState, state);
    assert.equal(api.calls.filter((c) => c.op === "sync").length, 1);
  });
}

test("promotion syncs first and stores its key before the request", async () => {
  const backend = new MemoryBackend();
  let keyStoredFirst = false;
  const api = fakeApi({
    async promote(ws, id, key, revision) {
      keyStoredFirst = (await backend.get(id)).promotionKey === key;
      api.calls.push({ op: "promote", key, revision });
      return { state: "committed", key, canon_ids: ["NUM-CHR-000009"], records: [], result: {}, replayed: false };
    },
  });
  const lane = new DraftLane(backend, api);
  const draft = await newDraft(lane);
  await lane.save(draft.id, { content: { name: "Ada final" } });
  const result = await lane.promote(draft.id);
  assert.equal(result.canon_ids[0], "NUM-CHR-000009");
  assert.ok(keyStoredFirst);
  const promote = api.calls.find((c) => c.op === "promote");
  assert.match(promote.key, /^promote-[0-9a-f-]{36}$/);
  assert.equal(promote.revision, (await lane.get(draft.id)).serverRevision); // the synced revision
  assert.deepEqual(api.drafts.get(draft.id).content, { name: "Ada final" }); // the latest text was synced first
  assert.ok((await lane.get(draft.id)).promotedAt);
  assert.deepEqual(await lane.list(USER, WS), []);
});

test("an unknown promotion outcome keeps the key; the retry reuses it", async () => {
  let attempt = 0;
  const api = fakeApi({
    async promote(ws, id, key) {
      attempt += 1;
      api.calls.push({ op: "promote", key });
      if (attempt === 1) throw new TypeError("Failed to fetch");
      return { state: "committed", key, canon_ids: ["NUM-CHR-000009"], records: [], result: {}, replayed: true };
    },
  });
  const lane = new DraftLane(new MemoryBackend(), api);
  const draft = await newDraft(lane);
  await assert.rejects(lane.promote(draft.id), /result isn't known yet/);
  assert.ok((await lane.get(draft.id)).promotionKey);
  await lane.promote(draft.id);
  const keys = api.calls.filter((c) => c.op === "promote").map((c) => c.key);
  assert.equal(keys[0], keys[1]);
});

test("a lost promotion response resolves through the outcome endpoint", async () => {
  const api = fakeApi({
    async promote() {
      throw new TypeError("Failed to fetch");
    },
    async outcome(ws, id, key) {
      return { state: "committed", key, canon_ids: ["NUM-CHR-000010"] };
    },
  });
  const lane = new DraftLane(new MemoryBackend(), api);
  const draft = await newDraft(lane);
  const result = await lane.promote(draft.id);
  assert.deepEqual(result.canon_ids, ["NUM-CHR-000010"]);
  assert.ok((await lane.get(draft.id)).promotedAt);
});

test("a definite failure clears the key and keeps the draft", async () => {
  const api = fakeApi({
    async promote(ws, id, key) {
      api.calls.push({ op: "promote", key });
      throw new DraftApiError("This draft isn't complete yet.", 422, {
        code: "draft_invalid",
        promotion: { state: "failed", key, reserved: false },
      });
    },
  });
  const lane = new DraftLane(new MemoryBackend(), api);
  const draft = await newDraft(lane);
  await assert.rejects(lane.promote(draft.id), /isn't complete yet/);
  const stored = await lane.get(draft.id);
  assert.equal(stored.promotionKey, null);
  assert.equal(stored.promotedAt, null);
  assert.deepEqual(stored.content, { name: "Ada" });
  await assert.rejects(lane.promote(draft.id));
  const keys = api.calls.filter((c) => c.op === "promote").map((c) => c.key);
  assert.notEqual(keys[0], keys[1]); // a new key after a definite failure
});

test("an edit draft without its starting version can't be promoted", async () => {
  const lane = new DraftLane(new MemoryBackend(), fakeApi());
  const draft = await lane.create({ account: USER, workspace: WS, kind: "learning-block", scope: "learning-block:NUM-SCN-000001", title: "t", content: {}, targetId: "NUM-SCN-000001" });
  await assert.rejects(lane.promote(draft.id), /starting version/);
  await lane.setTarget(draft.id, await lane.fetchBase(WS, "NUM-SCN-000001"));
  await lane.promote(draft.id);
});

test("another account on this device never sees these drafts", async () => {
  const backend = new MemoryBackend();
  const lane = new DraftLane(backend, fakeApi());
  await newDraft(lane, USER, WS);
  await newDraft(lane, SIGNED_OUT, null);
  assert.equal((await lane.list(USER, WS)).length, 1);
  assert.equal((await lane.list("NUM-USR-000002", WS)).length, 0);
  assert.equal((await lane.list(SIGNED_OUT, null)).length, 1);
});

test("signed-out drafts attach to an account only when asked", async () => {
  const api = fakeApi();
  const lane = new DraftLane(new MemoryBackend(), api);
  const draft = await newDraft(lane, SIGNED_OUT, null);
  assert.equal((await lane.list(USER, WS)).length, 0);
  assert.equal(await lane.attachSignedOutDrafts(USER, WS), 1);
  await settle(lane, draft.id);
  const stored = await lane.get(draft.id);
  assert.equal(stored.account, USER);
  assert.equal(stored.syncState, "synced");
});

test("discard is restorable, and expired drafts are purged", async () => {
  const lane = new DraftLane(new MemoryBackend(), fakeApi());
  const draft = await newDraft(lane);
  await lane.discard(draft.id);
  assert.equal((await lane.list(USER, WS)).length, 0);
  assert.equal((await lane.list(USER, WS, { discarded: true })).length, 1);
  await lane.restore(draft.id);
  assert.equal((await lane.list(USER, WS)).length, 1);
  await lane.discard(draft.id);
  await lane.purgeExpired(Date.now() + 31 * 24 * 3600 * 1000);
  assert.equal(await lane.get(draft.id), undefined);
});

test("an unconfirmed commit (503 promotion_outcome_unknown) keeps the key for the retry", async () => {
  let attempt = 0;
  const api = fakeApi({
    async promote(ws, id, key) {
      attempt += 1;
      api.calls.push({ op: "promote", key });
      if (attempt === 1) {
        throw new DraftApiError("The promotion reached Canon, but its completion couldn't be confirmed.", 503, {
          code: "promotion_outcome_unknown",
          promotion: { state: "in_progress", key },
        });
      }
      return { state: "committed", key, canon_ids: ["NUM-BOOK-000009"], records: [], result: {}, replayed: true };
    },
    async outcome(ws, id, key) {
      return { state: "in_progress", key };
    },
  });
  const lane = new DraftLane(new MemoryBackend(), api);
  const draft = await newDraft(lane);
  await assert.rejects(lane.promote(draft.id), /result isn't known yet/);
  assert.ok((await lane.get(draft.id)).promotionKey);
  const result = await lane.promote(draft.id);
  assert.deepEqual(result.canon_ids, ["NUM-BOOK-000009"]);
  const keys = api.calls.filter((c) => c.op === "promote").map((c) => c.key);
  assert.equal(keys[0], keys[1]);
});
