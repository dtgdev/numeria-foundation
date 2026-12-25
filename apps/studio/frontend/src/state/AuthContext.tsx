import {
  createContext,
  useCallback,
  useEffect,
  useState,
} from "react";

import type {
  PropsWithChildren,
} from "react";

import {
  getCurrentUser,
  listKnownUsers,
  login as apiLogin,
  logout as apiLogout,
} from "../api/auth";

import type {
  UserSummary,
} from "../api/auth";

import {
  getAuthConfig,
  registerPasskey,
  signInWithPasskey as apiSignInWithPasskey,
} from "../api/passkeys";

import type { AuthConfig } from "../api/passkeys";

interface AuthContextValue {
  /** `null` while the initial `GET /api/auth/me` is still in flight
   * *and* whenever signed out -- `status` below is what distinguishes
   * "still checking" from "confirmed signed out," so a sign-in
   * control never flashes "Sign in" for a moment before the real
   * session resolves. */
  user: UserSummary | null;
  status: "loading" | "signed-in" | "signed-out";

  /** Every active `User` in the Canon -- the sign-in dialog's picker
   * list. Fetched lazily (`loadKnownUsers`) rather than on mount,
   * since most page loads never open the sign-in dialog at all. */
  knownUsers: UserSummary[];
  knownUsersLoading: boolean;
  loadKnownUsers: () => Promise<void>;

  signIn: (identifier: string) => Promise<void>;
  signOut: () => Promise<void>;

  /** B1: how sign-in works here (null until loaded or if unreachable). */
  authConfig: AuthConfig | null;
  /** B1: sign in with a passkey (Face ID, Touch ID, a security key...). */
  signInWithPasskey: () => Promise<void>;
  /** B1: register a passkey with a CLI set-up code, then sign in with it. */
  setUpPasskey: (label: string, enrolmentCode: string) => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

function AuthProvider({ children }: PropsWithChildren) {
  const [user, setUser] = useState<UserSummary | null>(null);
  const [status, setStatus] = useState<
    "loading" | "signed-in" | "signed-out"
  >("loading");

  const [knownUsers, setKnownUsers] = useState<UserSummary[]>([]);
  const [authConfig, setAuthConfig] = useState<AuthConfig | null>(null);

  useEffect(() => {
    getAuthConfig().then(setAuthConfig).catch(() => setAuthConfig(null));
  }, []);
  const [knownUsersLoading, setKnownUsersLoading] = useState(false);

  useEffect(() => {
    let cancelled = false;

    getCurrentUser()
      .then((resolved) => {
        if (cancelled) return;
        setUser(resolved);
        setStatus(resolved ? "signed-in" : "signed-out");
      })
      .catch(() => {
        // A network/backend hiccup on the initial check is treated
        // exactly like "signed out" -- there is no session store to
        // recover from here besides the cookie itself, and the sign-
        // in control's own retry (opening the dialog) will surface
        // any real backend problem.
        if (!cancelled) setStatus("signed-out");
      });

    return () => {
      cancelled = true;
    };
  }, []);

  const loadKnownUsers = useCallback(async () => {
    setKnownUsersLoading(true);

    try {
      // In passkey mode the backend answers 404: there is no list to pick from.
      setKnownUsers(await listKnownUsers().catch(() => []));
    } finally {
      setKnownUsersLoading(false);
    }
  }, []);

  const signIn = useCallback(async (identifier: string) => {
    const signedInUser = await apiLogin(identifier);
    setUser(signedInUser);
    setStatus("signed-in");
  }, []);

  const signInWithPasskey = useCallback(async () => {
    const signedInUser = await apiSignInWithPasskey();
    setUser(signedInUser);
    setStatus("signed-in");
  }, []);

  const setUpPasskey = useCallback(async (label: string, enrolmentCode: string) => {
    await registerPasskey(label, enrolmentCode);
    const signedInUser = await apiSignInWithPasskey();
    setUser(signedInUser);
    setStatus("signed-in");
  }, []);

  const signOut = useCallback(async () => {
    await apiLogout();
    setUser(null);
    setStatus("signed-out");
  }, []);

  return (
    <AuthContext.Provider
      value={{
        user,
        status,
        knownUsers,
        knownUsersLoading,
        loadKnownUsers,
        signIn,
        signOut,
        authConfig,
        signInWithPasskey,
        setUpPasskey,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export { AuthContext, AuthProvider };
