import { useContext, useState } from "react";

import AccountSecurity from "./AccountSecurity";
import { passkeysSupported } from "../../../api/passkeys";

import { canonAccessNotice } from "../../../api/canonAccess";
import { CanonAccessContext } from "../../../state/canonAccessValue";

import { useAuth } from "../../../hooks";
import { draftLane } from "../../../drafts/draftLane";

import {
  Button,
  Dialog,
  StatusMessage,
} from "../../ui";

import "./AccountControl.css";

function defaultPasskeyLabel(): string {
  const platform = typeof navigator !== "undefined" ? navigator.platform || "" : "";
  if (/mac/i.test(platform)) return "Mac";
  if (/win/i.test(platform)) return "Windows PC";
  if (/iphone|ipad/i.test(platform)) return "iPhone or iPad";
  return "This device";
}

function errorMessage(error: unknown): string {
  if (error instanceof Error) return error.message;
  return "Something went wrong.";
}

/**
 * v0.83.0 -- "Authentication". Replaces v0.82.0's per-panel "Acting
 * as" selector: rendered once, permanently, in `StudioShell`'s header
 * (via the new `accountControl` slot, alongside `contextSelector`/
 * `toolbar`/`refreshAction`) so every Studio -- not just Workspace
 * Studio's Members panel -- shares one real signed-in identity.
 *
 * Signing in (B1): "Sign in with a passkey" proves who you are with
 * Face ID, Touch ID, Windows Hello or a security key. While local mode
 * allows it (`auth.mode: id-only`, the default), the old picker of known
 * Users is still offered below it, clearly labelled as unverified. A
 * first passkey is set up with a one-time code from `forge auth enrol`.
 */
export default function AccountControl() {
  const {
    user, status, knownUsers, knownUsersLoading, loadKnownUsers, signIn, signOut,
    authConfig, signInWithPasskey, setUpPasskey,
  } = useAuth();
  const [setUpOpen, setSetUpOpen] = useState(false);
  const [code, setCode] = useState("");
  const [label, setLabel] = useState(defaultPasskeyLabel());
  const [securityOpen, setSecurityOpen] = useState(false);
  const idOnlyAllowed = authConfig?.id_only_sign_in ?? true;
  const passkeysAvailable = Boolean(authConfig?.passkeys) && passkeysSupported();

  const [dialogOpen, setDialogOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [signOutError, setSignOutError] = useState<string | null>(null);
  // C3: say up front when this session can't make changes, from the
  // same shared access check that disables write controls.
  const access = useContext(CanonAccessContext)?.access ?? null;
  const notice = canonAccessNotice(access);

  function openDialog() {
    setError(null);
    setSetUpOpen(false);
    setDialogOpen(true);
    if (idOnlyAllowed) void loadKnownUsers();
  }

  async function handlePasskey(action: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await action();
      setDialogOpen(false);
      setCode("");
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function handleSignIn(identifier: string) {
    setBusy(true);
    setError(null);

    try {
      await signIn(identifier);
      setDialogOpen(false);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  /** Studio Draft Lane §4.11: warn before signing out with unsynced drafts,
   * and offer to sync first. Unsynced drafts stay on this device, tied to
   * this account; another account signing in never sees them. */
  async function signOutWithDrafts(account: string) {
    const lane = draftLane();
    let unsynced = await lane.unsynced(account).catch(() => []);
    if (unsynced.length > 0) {
      const syncFirst = window.confirm(
        `${unsynced.length} ${unsynced.length === 1 ? "draft hasn't" : "drafts haven't"} synced to your account yet. Sync before signing out?\n\nOK: sync first. Cancel: sign out now (they stay on this device until you sign in again here).`,
      );
      if (syncFirst) {
        await Promise.all(unsynced.map((d) => lane.syncNow(d.id)));
        unsynced = await lane.unsynced(account).catch(() => []);
        if (
          unsynced.length > 0 &&
          !window.confirm(
            `${unsynced.length} ${unsynced.length === 1 ? "draft" : "drafts"} still couldn't sync. Sign out anyway? They stay on this device until you sign in again here.`,
          )
        ) {
          return;
        }
      }
    }
    setSignOutError(null);
    try {
      await signOut();
    } catch (err) {
      // Offline or the server unreachable: say so instead of failing silently.
      setSignOutError(`Couldn't sign out: ${errorMessage(err)}`);
    }
  }

  if (status === "loading") {
    return <div className="numeria-account-control numeria-account-loading" />;
  }

  if (status === "signed-in" && user) {
    return (
      <div className="numeria-account-control">
        <span className="numeria-account-signed-in">
          Signed in as <strong>{user.display_name}</strong>
        </span>
        <Button variant="ghost" onClick={() => setSecurityOpen(true)}>
          Passkeys &amp; sessions
        </Button>
        <Button variant="ghost" onClick={() => void signOutWithDrafts(user.id)}>
          Sign out
        </Button>
        <AccountSecurity open={securityOpen} onClose={() => setSecurityOpen(false)} />
        {notice && (
          <span className="numeria-account-notice" role="status" data-testid="canon-access-notice">
            {notice}
          </span>
        )}
        {signOutError && (
          <span className="numeria-account-error" role="alert">
            {signOutError}
          </span>
        )}
      </div>
    );
  }

  return (
    <div className="numeria-account-control">
      <Button variant="secondary" onClick={openDialog}>
        Sign in
      </Button>
      {notice && (
        <span className="numeria-account-notice" role="status" data-testid="canon-access-notice">
          {notice}
        </span>
      )}

      <Dialog
        open={dialogOpen}
        title={setUpOpen ? "Set up a passkey" : "Sign in"}
        description={
          setUpOpen
            ? "Enter the one-time code from `forge auth enrol --user <your ID>`, then confirm with Face ID, Touch ID or your security key."
            : "Sign in with a passkey on this device."
        }
        onClose={() => setDialogOpen(false)}
        width="small"
      >
        {error && <StatusMessage tone="danger">{error}</StatusMessage>}

        {!passkeysAvailable && (
          <StatusMessage tone="info">
            Passkeys aren&rsquo;t available on this page. Open the Studio at http://localhost:5173 in a current browser.
          </StatusMessage>
        )}

        {setUpOpen ? (
          <form
            className="numeria-account-setup"
            onSubmit={(event) => {
              event.preventDefault();
              void handlePasskey(() => setUpPasskey(label, code));
            }}
          >
            <label>
              Set-up code
              <input
                value={code}
                onChange={(event) => setCode(event.target.value)}
                placeholder="ABCD-EFGH-JKLM"
                autoComplete="one-time-code"
                required
              />
            </label>
            <label>
              Name for this passkey
              <input value={label} onChange={(event) => setLabel(event.target.value)} maxLength={80} />
            </label>
            <div className="numeria-account-actions">
              <Button type="submit" disabled={busy || !passkeysAvailable || code.trim() === ""}>
                Create passkey
              </Button>
              <Button variant="ghost" type="button" onClick={() => setSetUpOpen(false)}>
                Back
              </Button>
            </div>
          </form>
        ) : (
          <>
            <div className="numeria-account-actions">
              <Button
                disabled={busy || !passkeysAvailable}
                onClick={() => void handlePasskey(signInWithPasskey)}
                data-testid="passkey-sign-in"
              >
                Sign in with a passkey
              </Button>
              <Button variant="ghost" type="button" onClick={() => { setError(null); setSetUpOpen(true); }}>
                Set up a passkey
              </Button>
            </div>

            {idOnlyAllowed && (
              <section className="numeria-account-id-only">
                <h3>Or continue without proving who you are</h3>
                <p>
                  Picks a known User by name only. Changes are recorded as unverified. Your owner
                  can turn this off (<code>auth.mode: passkey</code>).
                </p>

                {knownUsersLoading && <p>Loading users…</p>}

                {!knownUsersLoading && knownUsers.length === 0 && (
                  <StatusMessage tone="info">
                    No active Users exist in the Canon yet.
                  </StatusMessage>
                )}

                <ul className="numeria-account-picker">
                  {knownUsers.map((candidate) => (
                    <li key={candidate.id}>
                      <button
                        type="button"
                        className="numeria-account-picker-row"
                        disabled={busy}
                        onClick={() => void handleSignIn(candidate.id)}
                      >
                        <strong>{candidate.display_name}</strong>
                        <small>{candidate.email}</small>
                      </button>
                    </li>
                  ))}
                </ul>
              </section>
            )}
          </>
        )}
      </Dialog>
    </div>
  );
}
