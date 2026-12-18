/** `useDraftLane`: a screen's connection to the Studio Draft Lane.
 *
 * The screen keeps its own state and calls `update(content)` whenever it
 * changes. The hook saves to the device about a second after typing
 * stops, and at once when the page is hidden or closed (§4.2), then syncs
 * to the account. Reopening the screen, or "Resume" in Home, gives the
 * draft back through `restored`, which the screen loads into its state.
 * Untouched screens never create a draft.
 */

import { useCallback, useEffect, useRef, useState } from "react";

import type { DraftKind, DraftTarget, PromotionResult } from "../api/drafts";
import { useAuth, useStudio } from "../hooks";
import { SIGNED_OUT } from "./deviceStore";
import type { DeviceDraft } from "./deviceStore";
import { draftLane } from "./draftLane";
import { takeResume, takeResumeOfKind } from "./resume";

export const SAVE_DEBOUNCE_MS = 1000;

export type DraftStatusKind =
  | "idle"
  | "saving"
  | "saved-device"
  | "saved-account"
  | "not-synced"
  | "signed-out"
  | "signin-needed"
  | "no-access"
  | "too-large"
  | "unavailable";

export interface DraftStatusView {
  kind: DraftStatusKind;
  label: string;
  detail?: string;
}

export function describeStatus(
  draft: DeviceDraft | null,
  saving: boolean,
  available: boolean,
): DraftStatusView {
  if (!available) return { kind: "unavailable", label: "Drafts can't be saved in this browser" };
  if (saving) return { kind: "saving", label: "Saving on this device…" };
  if (!draft) return { kind: "idle", label: "Drafts save automatically on this device" };
  if (draft.account === SIGNED_OUT || !draft.workspace) {
    return { kind: "signed-out", label: "Saved on this device", detail: "Not synced: sign in to keep this on your account" };
  }
  switch (draft.syncState) {
    case "synced":
      return {
        kind: "saved-account",
        label: `Saved to your account · ${new Date(draft.lastSyncedAt ?? draft.updatedAt).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })}`,
      };
    case "signin-needed":
      return { kind: "signin-needed", label: "Not synced yet. Kept on this device", detail: "Sign in again to sync." };
    case "no-access":
      return { kind: "no-access", label: "Not synced yet. Kept on this device", detail: "You no longer have access to this workspace." };
    case "too-large":
      return { kind: "too-large", label: "Not synced yet. Kept on this device", detail: "This draft is over the 1 MB limit." };
    default:
      return draft.lastSyncFailed
        ? { kind: "not-synced", label: "Not synced yet. Kept on this device" }
        : { kind: "saved-device", label: "Saved on this device" };
  }
}

export interface UseDraftLaneOptions<T> {
  kind: DraftKind;
  /** Which screen (and record, for edits) the draft belongs to. */
  scope: string;
  /** False while the screen is closed. */
  enabled: boolean;
  /** The record an edit draft changes (edit kinds only). */
  targetId?: string | null;
  title: (content: T) => string;
  /** Content that counts as "nothing typed yet". */
  isEmpty?: (content: T) => boolean;
  /** Reopen the newest open draft for this screen (default). False: only
   * a Home "Resume" reopens one; the screen starts fresh otherwise. */
  resumeOpen?: boolean;
}

export interface DraftLaneHandle<T> {
  draftId: string | null;
  status: DraftStatusView;
  /** The draft to load into the screen, once, when it opens or resumes. */
  restored: T | null;
  /** Call after loading `restored` into the screen's state. */
  ackRestored: () => void;
  update: (content: T) => void;
  flush: () => Promise<void>;
  /** Save, sync and promote. Throws an Error with a readable message. */
  promote: (content?: T) => Promise<PromotionResult>;
  /** Move the current draft to "Recently discarded" and start fresh. */
  discard: () => Promise<void>;
  /** After a successful promotion: the next change starts a new draft. */
  finish: () => void;
  /** For edits started while signed out: take the current record as the starting point. */
  needsBase: boolean;
  adoptCurrentBase: () => Promise<void>;
  persistent: boolean | null;
}

let persistRequested: Promise<boolean | null> | null = null;

function requestPersistence(): Promise<boolean | null> {
  if (!persistRequested) {
    persistRequested =
      typeof navigator !== "undefined" && navigator.storage?.persist
        ? navigator.storage.persist().catch(() => null)
        : Promise.resolve(null);
  }
  return persistRequested;
}

let availability: Promise<boolean> | null = null;

function storageAvailable(): Promise<boolean> {
  if (!availability) {
    const backend = draftLane().backend as { available?: () => Promise<boolean> };
    availability = backend.available ? backend.available() : Promise.resolve(true);
  }
  return availability;
}

const EDIT_KINDS: DraftKind[] = ["learning-block", "scene-context"];

export function useDraftLane<T>(options: UseDraftLaneOptions<T>): DraftLaneHandle<T> {
  const { kind, scope, enabled, targetId = null, resumeOpen = true } = options;
  const { user } = useAuth();
  const { activeWorkspaceId } = useStudio();
  const account = user?.id ?? SIGNED_OUT;
  const workspace = user ? activeWorkspaceId : null;

  const [draft, setDraft] = useState<DeviceDraft | null>(null);
  const [saving, setSaving] = useState(false);
  const [available, setAvailable] = useState(true);
  const [restored, setRestored] = useState<T | null>(null);
  const [persistent, setPersistent] = useState<boolean | null>(null);

  const draftIdRef = useRef<string | null>(null);
  /** Edit drafts: the record's hash when the screen opened it (§4.8). */
  const baseRef = useRef<DraftTarget | null>(null);
  const pending = useRef<T | null>(null);
  const lastJson = useRef<string | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const saveChain = useRef<Promise<void>>(Promise.resolve());
  const optionsRef = useRef(options);
  optionsRef.current = options;
  const contextRef = useRef({ account, workspace });
  contextRef.current = { account, workspace };
  const scopeRef = useRef(scope);
  /** Draft ID per screen/record/account, so a late save never lands in another draft. */
  const idsByOwner = useRef(new Map<string, string>());

  const refresh = useCallback(async (id: string | null) => {
    setDraft(id ? ((await draftLane().get(id)) ?? null) : null);
  }, []);

  // Open: resume a draft from Home, or the newest open draft for this screen.
  useEffect(() => {
    // A different screen, record or account: forget the previous draft at once,
    // so nothing typed for it can be saved into the next one.
    scopeRef.current = `${scope}|${account}|${workspace ?? ""}`;
    draftIdRef.current = null;
    lastJson.current = null;
    setDraft(null);
    if (!enabled) return;
    let cancelled = false;
    void (async () => {
      const ok = await storageAvailable();
      if (cancelled) return;
      setAvailable(ok);
      if (!ok) return;
      void requestPersistence().then((granted) => !cancelled && setPersistent(granted));
      const lane = draftLane();
      void lane.purgeExpired();
      if (account !== SIGNED_OUT) void lane.syncAll(account);
      baseRef.current = null;
      if (EDIT_KINDS.includes(kind) && targetId && workspace && account !== SIGNED_OUT) {
        lane
          .fetchBase(workspace, targetId)
          .then((target) => {
            if (!cancelled) baseRef.current = target;
          })
          .catch(() => undefined);
      }
      // Create kinds have one screen each, so a resume matches by kind;
      // edit kinds match their exact record and field.
      const resume = EDIT_KINDS.includes(kind) ? takeResume(scope) : takeResumeOfKind(kind);
      let found: DeviceDraft | undefined;
      if (resume) found = await lane.get(resume.id);
      if (found && found.account !== account) found = undefined;
      if (!found && resumeOpen) found = await lane.findOpen(account, workspace, scope);
      if (cancelled) return;
      draftIdRef.current = found?.id ?? null;
      if (found) idsByOwner.current.set(scopeRef.current, found.id);
      lastJson.current = found ? JSON.stringify(found.content) : null;
      setDraft(found ?? null);
      setRestored(found ? (found.content as T) : null);
    })();
    return () => {
      cancelled = true;
    };
  }, [enabled, scope, account, workspace, kind, targetId, resumeOpen]);

  // Follow sync state changes and conflict splits.
  useEffect(
    () =>
      draftLane().subscribe((event) => {
        if (event.type === "redirect" && event.from === draftIdRef.current) {
          draftIdRef.current = event.to;
          idsByOwner.current.set(scopeRef.current, event.to);
          void refresh(event.to);
        } else if (event.type === "changed" && event.id === draftIdRef.current) {
          void refresh(event.id);
        }
      }),
    [refresh],
  );

  const saveNow = useCallback(async () => {
    if (timer.current) {
      clearTimeout(timer.current);
      timer.current = null;
    }
    const content = pending.current;
    if (content === null) return;
    pending.current = null;
    // Captured now: which screen/record/account this content belongs to.
    const owner = scopeRef.current;
    const base = baseRef.current;
    const { account: acct, workspace: ws } = contextRef.current;
    const title = optionsRef.current.title(content) || "Untitled";
    const run = async () => {
      const lane = draftLane();
      const current = idsByOwner.current.get(owner) ?? null;
      try {
        if (!current) {
          const created = await lane.create({
            account: acct,
            workspace: ws,
            kind,
            scope,
            title,
            content,
            targetId,
            target: base,
          });
          idsByOwner.current.set(owner, created.id);
          if (owner === scopeRef.current) {
            draftIdRef.current = created.id;
            setDraft(created);
          }
          if (!base && EDIT_KINDS.includes(kind) && targetId && ws && acct !== SIGNED_OUT) {
            lane
              .fetchBase(ws, targetId)
              .then((target) => lane.setTarget(created.id, target))
              .catch(() => undefined);
          }
        } else {
          const saved = await lane.save(current, { content, title });
          if (owner === scopeRef.current) setDraft(saved);
        }
      } catch {
        setAvailable(false);
      }
    };
    saveChain.current = saveChain.current.then(run, run);
    await saveChain.current;
    if (pending.current === null) setSaving(false);
  }, [kind, scope, targetId]);

  const update = useCallback(
    (content: T) => {
      if (!enabled) return;
      const json = JSON.stringify(content);
      if (json === lastJson.current) return;
      if (!draftIdRef.current && optionsRef.current.isEmpty?.(content)) return;
      lastJson.current = json;
      pending.current = content;
      setSaving(true);
      if (timer.current) clearTimeout(timer.current);
      timer.current = setTimeout(() => void saveNow(), SAVE_DEBOUNCE_MS);
    },
    [enabled, saveNow],
  );

  // Save at once when the page is hidden or closed, and when the screen closes.
  useEffect(() => {
    const flushNow = () => {
      if (pending.current !== null) void saveNow();
    };
    const onVisibility = () => {
      if (document.visibilityState === "hidden") flushNow();
    };
    document.addEventListener("visibilitychange", onVisibility);
    window.addEventListener("pagehide", flushNow);
    return () => {
      document.removeEventListener("visibilitychange", onVisibility);
      window.removeEventListener("pagehide", flushNow);
      flushNow();
    };
  }, [saveNow]);

  useEffect(() => {
    if (!enabled && pending.current !== null) void saveNow();
  }, [enabled, saveNow]);

  const flush = useCallback(async () => {
    await saveNow();
    await saveChain.current;
  }, [saveNow]);

  const promote = useCallback(
    async (content?: T) => {
      if (content !== undefined) {
        lastJson.current = JSON.stringify(content);
        pending.current = content;
      }
      await flush();
      const id = draftIdRef.current;
      if (!id) throw new Error("There's nothing to promote yet.");
      return draftLane().promote(id);
    },
    [flush],
  );

  const finish = useCallback(() => {
    idsByOwner.current.delete(scopeRef.current);
    draftIdRef.current = null;
    // lastJson keeps the promoted content, so the same text doesn't start a new draft.
    pending.current = null;
    setDraft(null);
  }, []);

  const discard = useCallback(async () => {
    if (timer.current) clearTimeout(timer.current);
    pending.current = null;
    setSaving(false);
    const id = draftIdRef.current;
    if (id) await draftLane().discard(id);
    finish();
    lastJson.current = null;
  }, [finish]);

  const adoptCurrentBase = useCallback(async () => {
    const id = draftIdRef.current;
    const { workspace: ws } = contextRef.current;
    if (!id || !ws || !targetId) throw new Error("Sign in and open the record first.");
    await draftLane().setTarget(id, await draftLane().fetchBase(ws, targetId));
  }, [targetId]);

  return {
    draftId: draft?.id ?? null,
    status: describeStatus(draft, saving, available),
    restored,
    ackRestored: () => setRestored(null),
    update,
    flush,
    promote,
    discard,
    finish,
    needsBase: Boolean(draft && EDIT_KINDS.includes(kind) && !draft.target?.base_sha256),
    adoptCurrentBase,
    persistent,
  };
}
