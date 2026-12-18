/** Studio Draft Lane engine: device saves, account sync, promotion (spec §4.2-4.11).
 *
 * * **Saves** go to the device store first. Sync never calls a Canon write
 *   endpoint: it only sends revisions to the draft store.
 * * **Sync** sends each confirmed device revision with a revision key
 *   (device ID, device revision, content hash) and the server revision it
 *   was built on. Network and 5xx errors retry with the same key and a
 *   backoff; 401 stops until sign-in; 403/404 stop for that draft (D7);
 *   413 stops until the content changes; a sync conflict (409) keeps both
 *   versions as separate drafts.
 * * **Promotion** is explicit. The device first syncs the latest revision,
 *   stores an idempotency key, then asks the server to promote. A retry
 *   reuses the key; a new key is issued only after a definite failure.
 */

import {
  DraftApiError,
  discardServerDraft,
  getEditBase,
  getPromotionOutcome,
  getServerDraft,
  listServerDrafts,
  promoteServerDraft,
  restoreServerDraft,
  syncServerDraft,
} from "../api/drafts";
import type { DraftKind, DraftTarget, PromotionResult, ServerDraftSummary } from "../api/drafts";
import {
  IndexedDbBackend,
  SIGNED_OUT,
  contentSha256,
  newDraftId,
  newPromotionKey,
  nowIso,
} from "./deviceStore";
import type { DeviceDraft, DraftBackend } from "./deviceStore";

export const PROMOTED_RETENTION_MS = 7 * 24 * 3600 * 1000; // D3
export const DISCARDED_RETENTION_MS = 30 * 24 * 3600 * 1000; // D3

export interface DraftApi {
  sync: typeof syncServerDraft;
  get: typeof getServerDraft;
  list: typeof listServerDrafts;
  base: typeof getEditBase;
  promote: typeof promoteServerDraft;
  outcome: typeof getPromotionOutcome;
  discard: typeof discardServerDraft;
  restore: typeof restoreServerDraft;
}

const realApi: DraftApi = {
  sync: syncServerDraft,
  get: getServerDraft,
  list: listServerDrafts,
  base: getEditBase,
  promote: promoteServerDraft,
  outcome: getPromotionOutcome,
  discard: discardServerDraft,
  restore: restoreServerDraft,
};

export type LaneEvent =
  | { type: "changed"; id: string }
  | { type: "redirect"; from: string; to: string };

const MAX_BACKOFF_MS = 60_000;

export class DraftLane {
  private listeners = new Set<(event: LaneEvent) => void>();
  private timers = new Map<string, ReturnType<typeof setTimeout>>();
  private backoff = new Map<string, number>();
  private inFlight = new Map<string, Promise<void>>();
  private deviceIdPromise: Promise<string> | null = null;
  readonly backend: DraftBackend;
  private readonly api: DraftApi;

  constructor(backend: DraftBackend, api: DraftApi = realApi) {
    this.backend = backend;
    this.api = api;
  }

  subscribe(listener: (event: LaneEvent) => void): () => void {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  }

  private emit(event: LaneEvent) {
    for (const listener of this.listeners) listener(event);
  }

  deviceId(): Promise<string> {
    if (!this.deviceIdPromise) {
      this.deviceIdPromise = (async () => {
        const existing = await this.backend.getMeta("device-id");
        if (existing) return existing;
        const created = `device-${crypto.randomUUID()}`;
        await this.backend.putMeta("device-id", created);
        return created;
      })();
      this.deviceIdPromise.catch(() => {
        this.deviceIdPromise = null;
      });
    }
    return this.deviceIdPromise;
  }

  // -- device layer ------------------------------------------------------

  async create(input: {
    account: string;
    workspace: string | null;
    kind: DraftKind;
    scope: string;
    title: string;
    content: unknown;
    targetId?: string | null;
    target?: DraftTarget | null;
  }): Promise<DeviceDraft> {
    const stamp = nowIso();
    const signedOut = input.account === SIGNED_OUT || !input.workspace;
    const draft: DeviceDraft = {
      id: newDraftId(),
      account: input.account,
      workspace: input.workspace,
      kind: input.kind,
      scope: input.scope,
      title: input.title,
      content: input.content,
      target: input.target ?? null,
      targetId: input.targetId ?? input.target?.canon_id ?? null,
      deviceRevision: 1,
      syncedDeviceRevision: 0,
      serverRevision: 0,
      syncState: signedOut ? "device-only" : "pending",
      promotionKey: null,
      promotedAt: null,
      promotedIds: null,
      discardedAt: null,
      createdAt: stamp,
      updatedAt: stamp,
      conflictOf: null,
    };
    await this.backend.put(draft);
    this.emit({ type: "changed", id: draft.id });
    this.scheduleSync(draft.id, 0);
    return draft;
  }

  /** One confirmed device save. Resolves when the IndexedDB transaction has completed. */
  async save(id: string, change: { content: unknown; title?: string }): Promise<DeviceDraft> {
    const draft = await this.backend.get(id);
    if (!draft) throw new Error("This draft no longer exists on this device.");
    draft.content = change.content;
    if (change.title !== undefined) draft.title = change.title;
    draft.deviceRevision += 1;
    draft.updatedAt = nowIso();
    if (draft.account === SIGNED_OUT || !draft.workspace) {
      draft.syncState = "device-only";
    } else if (draft.syncState !== "signin-needed" && draft.syncState !== "no-access") {
      draft.syncState = "pending";
    }
    await this.backend.put(draft);
    this.emit({ type: "changed", id });
    this.scheduleSync(id, 0);
    return draft;
  }

  async setTarget(id: string, target: DraftTarget): Promise<void> {
    const draft = await this.backend.get(id);
    if (!draft) return;
    draft.target = target;
    draft.targetId = target.canon_id;
    draft.updatedAt = nowIso();
    await this.backend.put(draft);
    this.emit({ type: "changed", id });
    this.scheduleSync(id, 0);
  }

  get(id: string) {
    return this.backend.get(id);
  }

  /** The current account's drafts in a workspace (device-only drafts of a signed-out user have none). */
  async list(account: string, workspace: string | null, options: { discarded?: boolean } = {}): Promise<DeviceDraft[]> {
    const drafts = await this.backend.all();
    return drafts
      .filter(
        (d) =>
          d.account === account &&
          (account === SIGNED_OUT || d.workspace === workspace) &&
          !d.promotedAt &&
          Boolean(d.discardedAt) === Boolean(options.discarded),
      )
      .sort((a, b) => b.updatedAt.localeCompare(a.updatedAt));
  }

  /** The newest open draft for a screen (and record). */
  async findOpen(account: string, workspace: string | null, scope: string): Promise<DeviceDraft | undefined> {
    return (await this.list(account, workspace)).find((d) => d.scope === scope);
  }

  async unsynced(account: string): Promise<DeviceDraft[]> {
    return (await this.backend.all()).filter(
      (d) => d.account === account && !d.promotedAt && !d.discardedAt && d.deviceRevision > d.syncedDeviceRevision,
    );
  }

  /** §4.11: after sign-in, attach device-only drafts to the account, only on confirmation. */
  async attachSignedOutDrafts(account: string, workspace: string): Promise<number> {
    const drafts = (await this.backend.all()).filter((d) => d.account === SIGNED_OUT && !d.promotedAt);
    for (const draft of drafts) {
      draft.account = account;
      draft.workspace = workspace;
      draft.serverRevision = 0;
      draft.syncedDeviceRevision = 0;
      draft.syncState = "pending";
      draft.updatedAt = nowIso();
      await this.backend.put(draft);
      this.emit({ type: "changed", id: draft.id });
      this.scheduleSync(draft.id, 0);
    }
    return drafts.length;
  }

  async purgeExpired(now = Date.now()): Promise<void> {
    for (const draft of await this.backend.all()) {
      const promoted = draft.promotedAt ? Date.parse(draft.promotedAt) : NaN;
      const discarded = draft.discardedAt ? Date.parse(draft.discardedAt) : NaN;
      if (now - promoted > PROMOTED_RETENTION_MS || now - discarded > DISCARDED_RETENTION_MS) {
        await this.backend.remove(draft.id);
      }
    }
  }

  // -- account layer -------------------------------------------------------

  scheduleSync(id: string, delayMs?: number) {
    const existing = this.timers.get(id);
    if (existing) clearTimeout(existing);
    const delay = delayMs ?? this.backoff.get(id) ?? 0;
    this.timers.set(
      id,
      setTimeout(() => {
        this.timers.delete(id);
        void this.syncNow(id);
      }, delay),
    );
  }

  /** Sync every draft of this account that has unsynced revisions (on load, on reconnect). */
  async syncAll(account: string): Promise<void> {
    for (const draft of await this.unsynced(account)) {
      if (draft.syncState === "signin-needed") {
        draft.syncState = "pending";
        await this.backend.put(draft);
      }
      this.scheduleSync(draft.id, 0);
    }
  }

  /** One sync attempt (serialized per draft). */
  syncNow(id: string): Promise<void> {
    const running = this.inFlight.get(id);
    if (running) return running.then(() => this.syncNow(id));
    const attempt = this.syncOnce(id).finally(() => this.inFlight.delete(id));
    this.inFlight.set(id, attempt);
    return attempt;
  }

  private async syncOnce(id: string): Promise<void> {
    const draft = await this.backend.get(id);
    if (!draft || draft.account === SIGNED_OUT || !draft.workspace) return;
    if (draft.promotedAt || draft.discardedAt) return;
    if (draft.deviceRevision <= draft.syncedDeviceRevision) return;
    if (draft.syncState === "no-access" || draft.syncState === "signin-needed" || draft.syncState === "too-large") return;
    if (typeof navigator !== "undefined" && navigator.onLine === false) {
      if (!draft.lastSyncFailed) await this.mark(id, { lastSyncFailed: true });
      return; // resumed by the `online` event
    }
    const sent = draft.deviceRevision;
    try {
      const result = await this.api.sync(draft.workspace, draft.id, {
        kind: draft.kind,
        title: draft.title,
        content: draft.content,
        revision_key: {
          device_id: await this.deviceId(),
          device_revision: sent,
          content_sha256: await contentSha256(draft.content),
        },
        base_server_revision: draft.serverRevision,
        target: draft.target,
      });
      const fresh = (await this.backend.get(id)) ?? draft;
      fresh.serverRevision = result.server_revision;
      fresh.syncedDeviceRevision = Math.max(fresh.syncedDeviceRevision, sent);
      fresh.syncState = fresh.deviceRevision > fresh.syncedDeviceRevision ? "pending" : "synced";
      fresh.lastSyncedAt = nowIso();
      fresh.lastSyncFailed = false;
      await this.backend.put(fresh);
      this.backoff.delete(id);
      this.emit({ type: "changed", id });
      if (fresh.syncState === "pending") this.scheduleSync(id, 0);
    } catch (error) {
      await this.handleSyncError(id, error);
    }
  }

  private async mark(id: string, change: Partial<DeviceDraft>) {
    const draft = await this.backend.get(id);
    if (!draft) return;
    Object.assign(draft, change);
    await this.backend.put(draft);
    this.emit({ type: "changed", id });
  }

  private async handleSyncError(id: string, error: unknown) {
    if (error instanceof DraftApiError) {
      if (error.status === 401) return this.mark(id, { syncState: "signin-needed" });
      if (error.status === 403 || error.status === 404) return this.mark(id, { syncState: "no-access" });
      if (error.status === 413) return this.mark(id, { syncState: "too-large" });
      if (error.status === 409 && error.code === "sync_conflict") return this.splitConflict(id);
      if (error.status === 409 && error.code === "draft_promoted") return this.mark(id, { promotedAt: nowIso() });
      if (error.status === 409 && error.code === "draft_discarded") return this.mark(id, { discardedAt: nowIso() });
      if (error.status < 500) return this.mark(id, { syncState: "pending", lastSyncFailed: true }); // not retried automatically
    }
    // Offline, network error or 5xx: retry with the same key, backing off.
    const next = Math.min((this.backoff.get(id) ?? 1000) * 2, MAX_BACKOFF_MS);
    this.backoff.set(id, next);
    await this.mark(id, { syncState: "pending", lastSyncFailed: true });
    this.scheduleSync(id, next);
  }

  /** §4.4 sync 409: keep both versions. This device's version becomes a new,
   * labelled draft; the original takes the account's version. */
  private async splitConflict(id: string): Promise<void> {
    const local = await this.backend.get(id);
    if (!local || !local.workspace) return;
    const stamp = nowIso();
    const copy: DeviceDraft = {
      ...structuredClone(local),
      id: newDraftId(),
      title: `${local.title} (this device, ${new Date(stamp).toLocaleString()})`,
      serverRevision: 0,
      syncedDeviceRevision: 0,
      syncState: "pending",
      promotionKey: null,
      createdAt: stamp,
      updatedAt: stamp,
      conflictOf: id,
    };
    await this.backend.put(copy);
    try {
      const server = await this.api.get(local.workspace, id);
      local.content = server.content;
      local.title = server.title;
      local.serverRevision = server.server_revision;
      local.syncedDeviceRevision = local.deviceRevision;
      local.syncState = "synced";
      local.updatedAt = server.updated_at;
      await this.backend.put(local);
    } catch {
      // The account copy can't be read now; the original stays as it was.
    }
    this.emit({ type: "redirect", from: id, to: copy.id });
    this.emit({ type: "changed", id });
    this.emit({ type: "changed", id: copy.id });
    this.scheduleSync(copy.id, 0);
  }

  /** Bring a draft saved from another device onto this one (Home "Resume"). */
  async importServerDraft(account: string, workspace: string, summary: ServerDraftSummary, scope: string): Promise<DeviceDraft> {
    const existing = await this.backend.get(summary.id);
    if (existing && existing.account === account) return existing;
    const server = await this.api.get(workspace, summary.id);
    const draft: DeviceDraft = {
      id: server.id,
      account,
      workspace,
      kind: server.kind,
      scope,
      title: server.title,
      content: server.content,
      target: server.target,
      targetId: server.target?.canon_id ?? null,
      deviceRevision: 1,
      syncedDeviceRevision: 1,
      serverRevision: server.server_revision,
      syncState: "synced",
      promotionKey: null,
      promotedAt: null,
      promotedIds: null,
      discardedAt: server.discarded_at,
      createdAt: server.created_at,
      updatedAt: server.updated_at,
      conflictOf: null,
    };
    await this.backend.put(draft);
    this.emit({ type: "changed", id: draft.id });
    return draft;
  }

  async fetchBase(workspace: string, canonId: string): Promise<DraftTarget> {
    return this.api.base(workspace, canonId);
  }

  async serverDrafts(workspace: string, discarded = false): Promise<ServerDraftSummary[]> {
    return this.api.list(workspace, discarded);
  }

  // -- discard / restore (§4.10) ---------------------------------------------

  async discard(id: string): Promise<void> {
    const draft = await this.backend.get(id);
    if (!draft) return;
    draft.discardedAt = nowIso();
    await this.backend.put(draft);
    this.emit({ type: "changed", id });
    if (draft.workspace && draft.account !== SIGNED_OUT && draft.serverRevision > 0) {
      await this.api.discard(draft.workspace, id).catch(() => undefined);
    }
  }

  async restore(id: string): Promise<void> {
    const draft = await this.backend.get(id);
    if (!draft) return;
    draft.discardedAt = null;
    draft.updatedAt = nowIso();
    await this.backend.put(draft);
    this.emit({ type: "changed", id });
    if (draft.workspace && draft.account !== SIGNED_OUT && draft.serverRevision > 0) {
      await this.api.restore(draft.workspace, id).catch(() => undefined);
    }
    this.scheduleSync(id, 0);
  }

  // -- promotion (§4.5, §4.6) -------------------------------------------------

  private async syncedForPromotion(id: string): Promise<DeviceDraft> {
    for (let attempt = 0; attempt < 3; attempt += 1) {
      await this.syncNow(id);
      const draft = await this.backend.get(id);
      if (!draft) throw new Error("This draft no longer exists on this device.");
      if (draft.deviceRevision <= draft.syncedDeviceRevision && draft.serverRevision > 0) return draft;
      if (draft.syncState === "signin-needed") throw new Error("Sign in again to promote this draft. It's kept on this device.");
      if (draft.syncState === "no-access") throw new Error("You no longer have access to this workspace. The draft is kept on this device.");
      if (draft.syncState === "too-large") throw new Error("This draft is too large to sync, so it can't be promoted. It's kept on this device.");
    }
    throw new Error("This draft couldn't be saved to your account, so it wasn't promoted. It's kept on this device; try again when you're back online.");
  }

  async promote(id: string): Promise<PromotionResult> {
    let draft = await this.backend.get(id);
    if (!draft) throw new Error("This draft no longer exists on this device.");
    if (draft.account === SIGNED_OUT || !draft.workspace) {
      throw new Error("Sign in to promote this draft to Canon. It's kept on this device.");
    }
    if ((draft.kind === "learning-block" || draft.kind === "scene-context") && !draft.target?.base_sha256) {
      throw new Error(
        "This edit was started while signed out, so the record's starting version isn't known. Use the current record as its starting point first.",
      );
    }
    draft = await this.syncedForPromotion(id);
    const workspace = draft.workspace as string;
    if (!draft.promotionKey) {
      draft.promotionKey = newPromotionKey();
      await this.backend.put(draft); // stored before the request is sent
    }
    const key = draft.promotionKey as string;
    try {
      const result = await this.api.promote(workspace, id, key, draft.serverRevision);
      await this.mark(id, { promotedAt: nowIso(), promotedIds: result.canon_ids });
      return result;
    } catch (error) {
      if (error instanceof DraftApiError && error.code === "stale_revision") {
        await this.mark(id, { syncState: "pending" });
        throw new Error("This draft changed while it was being promoted. Try again.");
      }
      const definite =
        error instanceof DraftApiError &&
        error.code !== "promotion_in_progress" &&
        (error.status < 500 || (error.detail?.promotion as { state?: string } | undefined)?.state === "failed");
      if (definite) {
        await this.mark(id, { promotionKey: null });
        if (error.code === "draft_already_promoted") await this.mark(id, { promotedAt: nowIso() });
        throw error;
      }
      // Unknown outcome (network error, or 5xx without a recorded result): ask.
      const outcome = await this.api.outcome(workspace, id, key).catch(() => null);
      if (outcome?.state === "committed") {
        await this.mark(id, { promotedAt: nowIso(), promotedIds: outcome.canon_ids ?? [] });
        return {
          state: "committed",
          key,
          canon_ids: outcome.canon_ids ?? [],
          records: [],
          result: outcome.result ?? null,
          replayed: true,
        };
      }
      if (outcome?.state === "failed" || outcome?.state === "needs_review") {
        await this.mark(id, { promotionKey: null });
        throw new Error(outcome.error?.message ?? "The promotion failed. Your draft is kept.");
      }
      throw new Error(
        "The promotion's result isn't known yet. Your draft is kept; promote again to check (it won't be applied twice).",
      );
    }
  }
}

let shared: DraftLane | null = null;

/** The app's one engine, on IndexedDB. */
export function draftLane(): DraftLane {
  if (!shared) {
    shared = new DraftLane(new IndexedDbBackend());
    if (typeof window !== "undefined") {
      window.addEventListener("online", () => {
        void shared?.backend.all().then((drafts) => {
          for (const d of drafts) if (d.deviceRevision > d.syncedDeviceRevision) shared?.scheduleSync(d.id, 0);
        });
      });
    }
  }
  return shared;
}

export function setDraftLaneForTests(lane: DraftLane | null) {
  shared = lane;
}
