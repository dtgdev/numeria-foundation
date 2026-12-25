import { useCallback, useEffect, useState } from "react";

import {
  endSession,
  listPasskeys,
  listSessions,
  passkeysSupported,
  registerPasskey,
  removePasskey,
} from "../../../api/passkeys";
import type { PasskeySummary, SessionSummary } from "../../../api/passkeys";
import { Button, Dialog, StatusMessage } from "../../ui";

function when(seconds: number | null): string {
  if (!seconds) return "never";
  return new Date(seconds * 1000).toLocaleString();
}

function message(error: unknown): string {
  return error instanceof Error ? error.message : "Something went wrong.";
}

/** B1: your passkeys and live sessions, each removable. Removing a passkey
 * also ends every session it started. Adding another passkey works right
 * after a passkey sign-in (otherwise, use a code from `forge auth enrol`). */
export default function AccountSecurity({ open, onClose }: { open: boolean; onClose: () => void }) {
  const [passkeys, setPasskeys] = useState<PasskeySummary[]>([]);
  const [sessions, setSessions] = useState<SessionSummary[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const [keys, live] = await Promise.all([listPasskeys(), listSessions()]);
      setPasskeys(keys);
      setSessions(live);
    } catch (err) {
      setError(message(err));
    }
  }, []);

  useEffect(() => {
    if (open) {
      setError(null);
      setNotice(null);
      void load();
    }
  }, [open, load]);

  async function run(action: () => Promise<unknown>, done: string) {
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      await action();
      setNotice(done);
      await load();
    } catch (err) {
      setError(message(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open={open} title="Passkeys and sessions" onClose={onClose} width="small">
      {error && <StatusMessage tone="danger">{error}</StatusMessage>}
      {notice && <StatusMessage tone="success">{notice}</StatusMessage>}

      <section className="numeria-account-security" data-testid="account-passkeys">
        <h3>Your passkeys</h3>
        {passkeys.length === 0 && <p>No passkeys yet. Ask for a set-up code with <code>forge auth enrol</code>.</p>}
        <ul>
          {passkeys.map((key) => (
            <li key={key.credential_id}>
              <span>
                <strong>{key.label}</strong>
                <small>Added {when(key.created_at)} · last used {when(key.last_used_at)}</small>
                {key.counter_warning && (
                  <small className="numeria-account-warning">
                    Warning: this passkey&rsquo;s counter went backwards (possible copy).
                  </small>
                )}
              </span>
              <Button
                variant="ghost"
                disabled={busy}
                onClick={() => {
                  if (window.confirm(`Remove the passkey “${key.label}”? Sessions it started end too.`)) {
                    void run(() => removePasskey(key.credential_id), `Removed “${key.label}”.`);
                  }
                }}
              >
                Remove
              </Button>
            </li>
          ))}
        </ul>
        <Button
          variant="secondary"
          disabled={busy || !passkeysSupported()}
          onClick={() => {
            const label = window.prompt("Name for the new passkey", "Another device");
            if (label !== null) void run(() => registerPasskey(label, null), "Passkey added.");
          }}
        >
          Add another passkey
        </Button>
      </section>

      <section className="numeria-account-security" data-testid="account-sessions">
        <h3>Signed-in sessions</h3>
        <ul>
          {sessions.map((session) => (
            <li key={session.session_id}>
              <span>
                <strong>
                  {session.signed_in_with === "passkey" ? "Passkey" : "Without a passkey (unverified)"}
                  {session.current ? " · this browser" : ""}
                </strong>
                <small>Started {when(session.created_at)} · last active {when(session.last_seen_at)}</small>
              </span>
              {!session.current && (
                <Button
                  variant="ghost"
                  disabled={busy}
                  onClick={() => void run(() => endSession(session.session_id), "Session ended.")}
                >
                  End
                </Button>
              )}
            </li>
          ))}
        </ul>
      </section>
    </Dialog>
  );
}
