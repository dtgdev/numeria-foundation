/** Studio Draft Lane: the device layer (spec §4.2, §4.3).
 *
 * Every change to a covered screen is written here, in IndexedDB, before
 * and regardless of any network call. A change counts as "Saved on this
 * device" only once its `readwrite` transaction fires `complete`; it asks
 * for `durability: "strict"` where the browser supports it.
 *
 * Drafts belong to an account (`account`: the signed-in user's ID, or
 * `SIGNED_OUT`) and a workspace. Screens and lists only ever see the
 * current account's drafts (§4.11): another account signing in on this
 * device never sees them.
 */

import type { DraftKind, DraftTarget } from "../api/drafts";

export const SIGNED_OUT = "signed-out";

export type SyncState =
  | "device-only" // signed out, or never synced
  | "pending" // changed since the last sync
  | "synced"
  | "signin-needed" // 401
  | "no-access" // 403 / 404 (D7)
  | "too-large"; // 413

export interface DeviceDraft {
  id: string;
  account: string;
  workspace: string | null;
  kind: DraftKind;
  /** Which screen (and record, for edits) this draft belongs to, e.g. `character-creator`. */
  scope: string;
  title: string;
  content: unknown;
  target: DraftTarget | null;
  /** For edit drafts: the record this draft edits, even before its base is known. */
  targetId: string | null;
  deviceRevision: number;
  /** The device revision the account copy last confirmed. */
  syncedDeviceRevision: number;
  serverRevision: number;
  syncState: SyncState;
  /** Set before a promotion request is sent; cleared only when it definitely failed. */
  promotionKey: string | null;
  promotedAt: string | null;
  promotedIds: string[] | null;
  discardedAt: string | null;
  createdAt: string;
  updatedAt: string;
  /** A conflict copy (§4.4, sync 409): what it was split from. */
  conflictOf: string | null;
  lastSyncedAt?: string;
  /** The last sync attempt failed and will be retried (offline, network error, 5xx). */
  lastSyncFailed?: boolean;
}

export interface DraftBackend {
  get(id: string): Promise<DeviceDraft | undefined>;
  put(draft: DeviceDraft): Promise<void>;
  remove(id: string): Promise<void>;
  all(): Promise<DeviceDraft[]>;
  getMeta(key: string): Promise<string | undefined>;
  putMeta(key: string, value: string): Promise<void>;
}

const DB_NAME = "numeria-studio-drafts";
const DB_VERSION = 1;

function promisify<T>(request: IDBRequest<T>): Promise<T> {
  return new Promise((resolve, reject) => {
    request.onsuccess = () => resolve(request.result);
    request.onerror = () => reject(request.error);
  });
}

export class IndexedDbBackend implements DraftBackend {
  private dbPromise: Promise<IDBDatabase> | null = null;

  private db(): Promise<IDBDatabase> {
    if (!this.dbPromise) {
      this.dbPromise = new Promise((resolve, reject) => {
        if (typeof indexedDB === "undefined") {
          reject(new Error("IndexedDB is not available."));
          return;
        }
        const open = indexedDB.open(DB_NAME, DB_VERSION);
        open.onupgradeneeded = () => {
          const db = open.result;
          if (!db.objectStoreNames.contains("drafts")) db.createObjectStore("drafts", { keyPath: "id" });
          if (!db.objectStoreNames.contains("meta")) db.createObjectStore("meta");
        };
        open.onsuccess = () => resolve(open.result);
        open.onerror = () => reject(open.error);
        open.onblocked = () => reject(new Error("The drafts database is blocked by another tab."));
      });
      this.dbPromise.catch(() => {
        this.dbPromise = null;
      });
    }
    return this.dbPromise;
  }

  /** Resolves only when the write transaction has completed (§4.3). */
  private async write(store: string, action: (s: IDBObjectStore) => void): Promise<void> {
    const db = await this.db();
    await new Promise<void>((resolve, reject) => {
      let tx: IDBTransaction;
      try {
        tx = db.transaction(store, "readwrite", { durability: "strict" } as IDBTransactionOptions);
      } catch {
        tx = db.transaction(store, "readwrite");
      }
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error);
      tx.onabort = () => reject(tx.error ?? new Error("The draft save was aborted."));
      action(tx.objectStore(store));
    });
  }

  async get(id: string) {
    const db = await this.db();
    return promisify<DeviceDraft | undefined>(db.transaction("drafts").objectStore("drafts").get(id));
  }

  put(draft: DeviceDraft) {
    return this.write("drafts", (s) => s.put(draft));
  }

  remove(id: string) {
    return this.write("drafts", (s) => s.delete(id));
  }

  async all() {
    const db = await this.db();
    return promisify<DeviceDraft[]>(db.transaction("drafts").objectStore("drafts").getAll());
  }

  async getMeta(key: string) {
    const db = await this.db();
    return promisify<string | undefined>(db.transaction("meta").objectStore("meta").get(key));
  }

  putMeta(key: string, value: string) {
    return this.write("meta", (s) => s.put(value, key));
  }

  /** Opens the database once; false means drafts can't be saved in this browser. */
  async available(): Promise<boolean> {
    try {
      await this.db();
      return true;
    } catch {
      return false;
    }
  }
}

/** For unit tests. */
export class MemoryBackend implements DraftBackend {
  drafts = new Map<string, DeviceDraft>();
  meta = new Map<string, string>();
  async get(id: string) {
    const draft = this.drafts.get(id);
    return draft ? structuredClone(draft) : undefined;
  }
  async put(draft: DeviceDraft) {
    this.drafts.set(draft.id, structuredClone(draft));
  }
  async remove(id: string) {
    this.drafts.delete(id);
  }
  async all() {
    return [...this.drafts.values()].map((d) => structuredClone(d));
  }
  async getMeta(key: string) {
    return this.meta.get(key);
  }
  async putMeta(key: string, value: string) {
    this.meta.set(key, value);
  }
}

export function nowIso(): string {
  return new Date().toISOString();
}

export function newDraftId(): string {
  return crypto.randomUUID();
}

export function newPromotionKey(): string {
  return `promote-${crypto.randomUUID()}`;
}

export async function contentSha256(content: unknown): Promise<string> {
  const bytes = new TextEncoder().encode(JSON.stringify(content ?? null));
  const digest = await crypto.subtle.digest("SHA-256", bytes);
  return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
}
