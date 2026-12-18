// F1 (Studio Draft Lane): Canon Write Integrity error messages reach the user.
// Run with: node --test tests/http-error.test.mjs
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

const { extractErrorMessage } = await vite.ssrLoadModule("/src/api/httpError.ts");
const api = await vite.ssrLoadModule("/src/api.ts");

const res = (status, statusText) => ({ status, statusText });

test("409 ambiguous_id shows its message and the files", () => {
  const msg = extractErrorMessage(
    { detail: { code: "ambiguous_id", id: "FIX-CHR-000001", message: "This ID is declared by more than one entity file; the edit was not made.", paths: ["knowledge/a/entity.yaml", "knowledge/b/entity.yaml"] } },
    res(409, "Conflict"),
  );
  assert.equal(msg, "This ID is declared by more than one entity file; the edit was not made. — Files: knowledge/a/entity.yaml, knowledge/b/entity.yaml");
});

test("422 canon_write_rejected shows its message and the findings", () => {
  const msg = extractErrorMessage(
    { detail: { code: "canon_write_rejected", message: "The write would break Canon integrity.", findings: [
      { code: "relationship.duplicate", message: "Duplicate relationship A→B." },
      { code: "x", message: "Second." }, { code: "y", message: "Third." }, { code: "z", message: "Fourth." },
    ] } },
    res(422, "Unprocessable Entity"),
  );
  assert.equal(msg, "The write would break Canon integrity. — Duplicate relationship A→B., Second., Third. and 1 more");
});

test("503 canon_write_unavailable and canon_scan_incomplete show their messages", () => {
  assert.equal(
    extractErrorMessage({ detail: { code: "canon_write_unavailable", message: "Canon writes are unavailable: lock timeout" } }, res(503, "Service Unavailable")),
    "Canon writes are unavailable: lock timeout",
  );
  assert.match(
    extractErrorMessage({ detail: { code: "canon_scan_incomplete", message: "Part of the Canon couldn't be read.", paths: ["knowledge/x/entity.yaml"] } }, res(503, "Service Unavailable")),
    /^Part of the Canon couldn't be read\. — Files: knowledge\/x\/entity\.yaml$/,
  );
});

test("404 not_found shows its message", () => {
  assert.equal(extractErrorMessage({ detail: { code: "not_found", id: "FIX-CHR-000009", message: "FIX-CHR-000009 was not found." } }, res(404, "Not Found")), "FIX-CHR-000009 was not found.");
});

test("existing shapes are unchanged", () => {
  assert.equal(extractErrorMessage({ detail: "Plain text." }, res(400, "Bad Request")), "Plain text.");
  assert.equal(extractErrorMessage({ detail: [{ loc: ["body", "name"], msg: "field required" }] }, res(422, "Unprocessable Entity")), "name: field required");
  assert.equal(extractErrorMessage(null, res(500, "Internal Server Error")), "Request failed: 500 Internal Server Error");
  assert.equal(extractErrorMessage({ detail: { code: "x" } }, res(500, "Internal Server Error")), "Request failed: 500 Internal Server Error");
});

test("publishCharacter never shows [object Object]", async () => {
  const realFetch = globalThis.fetch;
  globalThis.fetch = async () => new Response(
    JSON.stringify({ detail: { code: "canon_write_rejected", message: "Rejected for a reason.", findings: [] } }),
    { status: 422, statusText: "Unprocessable Entity", headers: { "Content-Type": "application/json" } },
  );
  try {
    await assert.rejects(api.publishCharacter({}), (error) => {
      assert.equal(error.message, "Rejected for a reason.");
      return true;
    });
  } finally {
    globalThis.fetch = realFetch;
  }
});
