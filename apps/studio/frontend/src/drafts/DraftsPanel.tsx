/** Home "Drafts" (spec §4.9-4.11, D4): unsaved work, kept apart from the
 * "In Progress" list of unfinished Canon records.
 *
 * Shows this account's drafts in the active workspace, from this device
 * and (when signed in) from the account, with their sync state, Resume
 * and Discard; and the recently discarded ones, restorable for 30 days
 * (D3). Device-only drafts made while signed out are offered for
 * attaching to the account after sign-in, never attached silently.
 */

import { useCallback, useEffect, useMemo, useState } from "react";

import { discardServerDraft, getServerDraft, restoreServerDraft } from "../api/drafts";
import type { ServerDraftSummary } from "../api/drafts";
import { Button, Card, StatusMessage } from "../components/ui";
import { useAuth, useStudio } from "../hooks";
import { SIGNED_OUT } from "./deviceStore";
import type { DeviceDraft } from "./deviceStore";
import { draftLane } from "./draftLane";
import { KIND_LABEL, KIND_SECTION, requestResume } from "./resume";
import { describeStatus } from "./useDraftLane";

import "./DraftsPanel.css";

interface Row {
  id: string;
  kind: DeviceDraft["kind"];
  title: string;
  updatedAt: string;
  state: string;
  device: DeviceDraft | null;
  server: ServerDraftSummary | null;
}

/** The screen scope for a draft that only exists in the account so far. */
function scopeFor(server: ServerDraftSummary, content?: unknown): string {
  const target = server.target?.canon_id ?? "";
  switch (server.kind) {
    case "character":
      return "character-creator";
    case "scene":
      return "scene-creator";
    case "story-blueprint":
      return "story-architect";
    case "learning-block":
      return `learning-block:${target}`;
    default: {
      const field = content && typeof content === "object" ? (content as { field?: string }).field : undefined;
      return field && field !== "draft" ? `scene-director:${target}:${field}` : `scene-context:${target}:draft`;
    }
  }
}

function when(iso: string): string {
  const date = new Date(iso);
  return Number.isNaN(date.getTime())
    ? ""
    : date.toLocaleString([], { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
}

export default function DraftsPanel() {
  const { user } = useAuth();
  const { activeWorkspaceId, setActiveSection } = useStudio();
  const account = user?.id ?? SIGNED_OUT;
  const workspace = user ? activeWorkspaceId : null;

  const [device, setDevice] = useState<DeviceDraft[]>([]);
  const [deviceDiscarded, setDeviceDiscarded] = useState<DeviceDraft[]>([]);
  const [server, setServer] = useState<ServerDraftSummary[]>([]);
  const [serverDiscarded, setServerDiscarded] = useState<ServerDraftSummary[]>([]);
  const [signedOutDrafts, setSignedOutDrafts] = useState<DeviceDraft[]>([]);
  const [available, setAvailable] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showDiscarded, setShowDiscarded] = useState(false);

  const load = useCallback(async () => {
    const lane = draftLane();
    try {
      await lane.purgeExpired();
      setDevice(await lane.list(account, workspace));
      setDeviceDiscarded(await lane.list(account, workspace, { discarded: true }));
      setSignedOutDrafts(user ? await lane.list(SIGNED_OUT, null) : []);
      setAvailable(true);
    } catch {
      setAvailable(false);
    }
    if (user && workspace) {
      try {
        setServer(await lane.serverDrafts(workspace));
        setServerDiscarded(await lane.serverDrafts(workspace, true));
        setError(null);
      } catch (caught) {
        setServer([]);
        setServerDiscarded([]);
        setError(caught instanceof Error ? caught.message : "Account drafts couldn't be loaded.");
      }
    } else {
      setServer([]);
      setServerDiscarded([]);
    }
  }, [account, workspace, user]);

  useEffect(() => {
    void load();
    if (user) void draftLane().syncAll(account);
    return draftLane().subscribe(() => void load());
  }, [load, user, account]);

  const merge = useCallback((local: DeviceDraft[], remote: ServerDraftSummary[]): Row[] => {
    const rows = new Map<string, Row>();
    for (const d of local) {
      rows.set(d.id, {
        id: d.id,
        kind: d.kind,
        title: d.title,
        updatedAt: d.updatedAt,
        state: describeStatus(d, false, true).detail ?? describeStatus(d, false, true).label,
        device: d,
        server: null,
      });
    }
    for (const s of remote) {
      const row = rows.get(s.id);
      if (row) {
        row.server = s;
      } else {
        rows.set(s.id, {
          id: s.id,
          kind: s.kind,
          title: s.title,
          updatedAt: s.updated_at,
          state: "Saved to your account (another device)",
          device: null,
          server: s,
        });
      }
    }
    return [...rows.values()].sort((a, b) => b.updatedAt.localeCompare(a.updatedAt));
  }, []);

  const rows = useMemo(() => merge(device, server), [merge, device, server]);
  const discardedRows = useMemo(() => merge(deviceDiscarded, serverDiscarded), [merge, deviceDiscarded, serverDiscarded]);

  async function resume(row: Row) {
    let draft = row.device;
    try {
      if (!draft && row.server && workspace) {
        const full = await getServerDraft(workspace, row.id);
        draft = await draftLane().importServerDraft(account, workspace, row.server, scopeFor(row.server, full.content));
      }
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "This draft couldn't be opened.");
      return;
    }
    if (!draft) return;
    setActiveSection(KIND_SECTION[draft.kind] as Parameters<typeof setActiveSection>[0]);
    requestResume({ id: draft.id, kind: draft.kind, scope: draft.scope, targetId: draft.targetId });
  }

  async function discard(row: Row) {
    if (row.device) {
      await draftLane().discard(row.id);
    } else if (row.server && workspace) {
      await discardServerDraft(workspace, row.id).catch(() => undefined);
    }
    await load();
  }

  async function restore(row: Row) {
    if (row.device) {
      await draftLane().restore(row.id);
    } else if (row.server && workspace) {
      await restoreServerDraft(workspace, row.id).catch(() => undefined);
    }
    await load();
  }

  async function attach() {
    if (!user || !workspace) return;
    await draftLane().attachSignedOutDrafts(user.id, workspace);
    await load();
  }

  return (
    <Card title="Drafts" description="Unsaved work. It's kept on this device and synced to your account, and isn't Canon until you promote it.">
      <div className="drafts-panel" data-testid="drafts-panel">
        {!available && (
          <StatusMessage tone="warning">Drafts can't be saved in this browser.</StatusMessage>
        )}

        {user && signedOutDrafts.length > 0 && (
          <StatusMessage
            tone="info"
            title={`${signedOutDrafts.length} ${signedOutDrafts.length === 1 ? "draft was" : "drafts were"} made on this device while signed out`}
            action={
              workspace ? (
                <Button variant="secondary" onClick={() => void attach()}>
                  Attach to my account
                </Button>
              ) : undefined
            }
          >
            {workspace
              ? "Attach them to your account and the active workspace to sync them? They stay on this device either way."
              : "Choose a workspace to attach them to your account."}
          </StatusMessage>
        )}

        {!user && rows.length > 0 && (
          <p className="drafts-panel-note">Not synced: sign in to keep these on your account.</p>
        )}

        {error && <StatusMessage tone="warning">{error}</StatusMessage>}

        {rows.length === 0 ? (
          <p className="drafts-panel-empty">No unsaved drafts.</p>
        ) : (
          <ul className="drafts-panel-list">
            {rows.map((row) => (
              <li key={row.id} className="drafts-panel-row">
                <div className="drafts-panel-text">
                  <span className="drafts-panel-kind">{KIND_LABEL[row.kind]}</span>
                  <strong>{row.title || "Untitled"}</strong>
                  <span className="drafts-panel-meta">
                    Last saved {when(row.updatedAt)} · {row.device ? row.state : "Saved to your account (another device)"}
                    {row.device && row.device.account === SIGNED_OUT ? " · This device only" : ""}
                  </span>
                </div>
                <div className="drafts-panel-actions">
                  <Button onClick={() => void resume(row)}>Resume</Button>
                  <Button variant="ghost" onClick={() => void discard(row)}>
                    Discard
                  </Button>
                </div>
              </li>
            ))}
          </ul>
        )}

        {discardedRows.length > 0 && (
          <div className="drafts-panel-discarded">
            <button type="button" className="drafts-panel-toggle" onClick={() => setShowDiscarded((v) => !v)}>
              {showDiscarded ? "Hide" : "Show"} recently discarded ({discardedRows.length})
            </button>
            {showDiscarded && (
              <ul className="drafts-panel-list">
                {discardedRows.map((row) => (
                  <li key={row.id} className="drafts-panel-row">
                    <div className="drafts-panel-text">
                      <span className="drafts-panel-kind">{KIND_LABEL[row.kind]}</span>
                      <strong>{row.title || "Untitled"}</strong>
                      <span className="drafts-panel-meta">Restorable for 30 days after discarding</span>
                    </div>
                    <div className="drafts-panel-actions">
                      <Button variant="secondary" onClick={() => void restore(row)}>
                        Restore
                      </Button>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
      </div>
    </Card>
  );
}
