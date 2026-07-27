import { useState } from "react";

import { useAuth } from "../../../hooks";

import {
  Button,
  Dialog,
  StatusMessage,
} from "../../ui";

import "./AccountControl.css";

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
 * No password field exists anywhere in this dialog -- signing in
 * means picking a known, active `User` by name/email from the
 * picker below (`GET /api/auth/users`), matching this release's
 * confirmed scope: a signed cookie proving *which* known User this
 * browser session is, not a credential proving anything more than
 * that.
 */
export default function AccountControl() {
  const { user, status, knownUsers, knownUsersLoading, loadKnownUsers, signIn, signOut } =
    useAuth();

  const [dialogOpen, setDialogOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function openDialog() {
    setError(null);
    setDialogOpen(true);
    void loadKnownUsers();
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

  if (status === "loading") {
    return <div className="numeria-account-control numeria-account-loading" />;
  }

  if (status === "signed-in" && user) {
    return (
      <div className="numeria-account-control">
        <span className="numeria-account-signed-in">
          Signed in as <strong>{user.display_name}</strong>
        </span>
        <Button variant="ghost" onClick={() => void signOut()}>
          Sign out
        </Button>
      </div>
    );
  }

  return (
    <div className="numeria-account-control">
      <Button variant="secondary" onClick={openDialog}>
        Sign in
      </Button>

      <Dialog
        open={dialogOpen}
        title="Sign in"
        description="No passwords here -- pick which known User this browser session is."
        onClose={() => setDialogOpen(false)}
        width="small"
      >
        {error && <StatusMessage tone="danger">{error}</StatusMessage>}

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
      </Dialog>
    </div>
  );
}
