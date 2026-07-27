# Authentication (v0.83.0)

v0.81.0 ("Permission Foundation") built the whole authorization model
-- `User`, `WorkspaceMembership`, five roles, nine capabilities, one
central evaluator -- but every caller still had to say who they were
on every single call: `forge ... --as-user`, or (after v0.82.0) an
`actor` query parameter the Members panel's "Acting as" selector
filled in by hand. v0.81.0's own docs called this out explicitly:
"Authentication -- login, sessions, OIDC, and an automatically
resolved current user -- is a planned v0.83 release." This release is
that: the Studio backend now resolves *who's asking* from a signed
session cookie, and the frontend stops asking.

## What this release is, and isn't

**Is:**
- A stateless, HMAC-signed session cookie (`app.services.session`) --
  no server-side session store, no expiring database row, just a
  `<payload>.<signature>` token the browser holds and the backend
  verifies against a locally generated secret.
- `POST /api/auth/login`, resolving an identifier (id or email) to a
  real, active `User` the exact same way `numeria_forge.permissions.
  resolve_user()` already does for `--as-user` -- and setting the
  cookie. `GET /api/auth/me`, `GET /api/auth/users` (the sign-in
  picker's data source), `POST /api/auth/logout`.
- Two FastAPI dependencies (`app.dependencies`) -- `get_current_user_
  optional` (never raises) and `require_current_user` (401 if signed
  out) -- and `workspace_members.py`'s six endpoints rewired to use
  them instead of v0.82.0's `actor` query parameter.
- A frontend `AuthContext`/`useAuth()`, an `AccountControl` in the
  Studio shell's header (sign in / "Signed in as ..." / sign out), and
  `MembersPanel.tsx`'s "Acting as" selector removed entirely.

**Isn't (deliberately, per this release's confirmed scope):**
- **No passwords, anywhere.** Signing in means picking a known, active
  `User` from a list -- there is nothing to hash, salt, rate-limit, or
  leak, because there is no secret the user supplies at all.
- **No OIDC / SSO / external identity provider.** This is a
  locally-run developer tool (`uvicorn ... --port 8001` on
  `127.0.0.1`, `npm run dev` on `localhost`, no public deployment) --
  wiring up an external provider would be solving a problem this
  application doesn't have.
- **No server-side session store.** The cookie *is* the session; there
  is no database row to revoke early, no "sign out everywhere" beyond
  clearing the one cookie. A stolen or leaked cookie is valid until it
  expires (14 days) or the secret is rotated (see "Threat model"
  below).
- **No secrets in the Canon.** v0.81.0's own rule -- "Do not store
  passwords, tokens, or authentication secrets in the Canon" --
  extends here to this backend's own signing key, which lives in a
  gitignored file *outside* `knowledge/` entirely.

This is a genuinely honest trade for what this application is today.
If Numeria Studio is ever deployed for multiple people on different
machines, this whole design needs revisiting -- see "Threat model."

## Session design (`app/services/session.py`)

Stdlib-only: `hmac`/`hashlib`/`json`/`base64`/`secrets`/`time`, no new
pip dependency. A token is:

```
base64url(json({"user_id": ..., "issued_at": ...})) + "." + base64url(hmac_sha256(payload, secret))
```

`create_token(user_id)` signs it; `verify_token(token)` checks the
signature with `hmac.compare_digest` (constant-time -- costs nothing
to do correctly even though timing barely matters for a localhost-
only tool), then rejects anything malformed, tampered with, issued in
the future, or older than `SESSION_TTL_SECONDS` (14 days), raising one
`InvalidSessionToken(reason)` for every failure mode. Callers
(`auth_service.resolve_session()`) never distinguish *why* a token was
rejected -- an untrustworthy session is treated identically to no
session at all.

The signing secret (`_load_or_create_secret()`) is 32 random bytes
(`secrets.token_bytes(32)`), generated once on first use and persisted
to `apps/studio/backend/.session_secret` -- `chmod 0o600` on a
best-effort basis, gitignored. Restarting the backend does not
invalidate existing sessions (the secret persists across restarts);
deleting that file does (a fresh secret makes every previously issued
token's signature invalid).

## `auth_service` and `/api/auth/*`

`app/services/auth_service.py` adds no identity concept beyond what
already exists: a session is a signed pointer at a real `User` entity
in the Canon, resolved through the exact same `resolve_user()` (id or
email, `account_status == "active"` required) v0.81.0's evaluator
already uses for `--as-user`/`actor`. There is no separate "account"
table, no email-verification flow, no anything -- if a `User` entity
exists and is active, they can sign in as themselves.

```
GET  /api/auth/users   -- every active User, for the sign-in picker
POST /api/auth/login   -- {identifier} -> resolve + set cookie
POST /api/auth/logout  -- clear cookie
GET  /api/auth/me      -- current session's User, or null (never 401)
```

`GET /api/auth/me` deliberately returns `200` with `null` rather than
`401` when signed out -- it's meant to be called unconditionally on
every app load, and a `401` there would just be noise the frontend
immediately swallows anyway.

The session cookie is set with `samesite="none"; secure=True`. This
needs explaining: the frontend (`localhost:517x`) and this API
(`127.0.0.1:8001`) are different hosts even though both run on the
same machine, so every request between them is cross-site by browser
rules -- `SameSite=Lax` (the usual default) silently drops the cookie
on cross-site `fetch()` calls, which would make the whole feature
appear broken with no error message. `SameSite=None` requires
`Secure`, which normally means HTTPS-only -- but Chromium and Firefox
both treat `127.0.0.1`/`localhost` as "potentially trustworthy"
origins, so a `Secure` cookie still round-trips correctly over plain
`http://` on loopback. This is the same reasoning that already
justified `main.py`'s pre-existing `allow_credentials=True` CORS
config with an explicit (non-wildcard) origin list -- this release
just supplies the credential CORS was already built to carry.

## FastAPI dependencies (`app/dependencies.py`)

```python
def get_current_user_optional(request: Request) -> UserSummary | None: ...
def require_current_user(request: Request) -> UserSummary: ...
```

Both read the `numeria_session` cookie and delegate to `auth_service.
resolve_session()` -- this module is just the `Depends()` wiring, not
a second place session validity gets decided.

`workspace_members.py`'s six endpoints (v0.82.0) were rewired:
`POST .../members` uses `get_current_user_optional` (preserving
`add_member()`'s own bootstrap rule -- a Workspace's first membership
has no one to authorize against yet); `PATCH`/`DELETE .../members/
{id}` and `POST .../transfer-ownership` use `require_current_user`
(`401` if signed out). `workspace_members_service.py`'s own
`actor: str | None` parameter shape is unchanged -- only where the
value comes from changed, from a query parameter to
`current_user.id`.

## Frontend

`api/auth.ts` mirrors `api/workspaceMembers.ts`'s fetch-wrapper
convention with one addition every call needs: `credentials:
"include"`, since `fetch` omits cookies on cross-origin requests
unless told otherwise. `state/AuthContext.tsx` fetches `GET /api/auth/
me` once on mount and exposes `{ user, status, knownUsers, signIn,
signOut }` via `useAuth()`; `status` distinguishes `"loading"` from a
confirmed `"signed-out"` so the sign-in control never flashes before
the real session resolves.

`AccountControl` (`components/layout/AccountControl`) is a new,
always-visible slot in `StudioShell`'s header (`accountControl` prop,
alongside `contextSelector`/`toolbar`/`refreshAction` -- the same
"applies Studio-wide, not to one section" contract those already
follow) -- "Sign in" opens a dialog listing known Users by name/email
(no password field, ever); once signed in it shows "Signed in as ..."
and "Sign out."

`MembersPanel.tsx`'s v0.82.0 "Acting as" `<select>` is gone entirely.
`actingOwner` (which gates the "Transfer ownership" button) now comes
from the real signed-in `useAuth()` user instead of local component
state; role-change/remove controls are disabled with an inline
"Sign in ... to change roles, remove members, or transfer ownership"
message when signed out, rather than silently sending a request the
backend will 401. `api/workspaceMembers.ts` no longer sends an
`actor` query parameter on any call.

## Threat model

Worth stating plainly, not just implying: this is not a security
boundary suitable for anything beyond "a single developer's own
machine, running trusted code." A cookie stolen from disk or a
process with access to `.session_secret` can forge a session for any
`User`. There is no rate limiting, no audit log of sign-ins, no way to
revoke one specific session without deleting the secret (which
invalidates *every* session at once). None of this matters for the
stated scope -- one person, one machine, no public deployment -- and
none of it should be quietly relied upon if that scope ever changes.

## Verification

`fastapi`/`pydantic`/`typer`/`pytest` are still not installed in this
sandbox, the same constraint every release since v0.74.0 has hit, so
verification followed the same pattern as v0.82.0's: `ast.parse` on
every new/touched backend `.py` file, `npx tsc -b` (zero errors), and
standalone scripts exercising the real, underlying logic directly.

- **`session.py`** -- 11 scenarios run directly against the real
  `create_token`/`verify_token` (stdlib-only, no FastAPI dependency,
  so this is a genuine functional test, not just a syntax check):
  round trip, a second token reusing the same persisted secret,
  tampered payload rejected, forged signature rejected, malformed
  token rejected, expired token rejected, a token just inside the TTL
  still verifying, a future-issued token rejected, distinct users
  producing distinct tokens, the secret file being created once, and
  a fresh module load reusing the persisted secret rather than
  generating a new one. All 11 passed.
- **Auth resolution logic** -- 10 scenarios run against the real
  Canon via `CanonLoader` + `resolve_user()` + `session.py` together
  (mirroring what `AuthService.list_known_users/login/
  resolve_session` do internally, since `auth_service.py` itself
  can't be imported without `pydantic`): at least one active `User`
  exists and `NUM-USR-000001` (Dawit) is among them; login resolves
  by id and by email to the same `User`; an unknown email/id resolves
  to `None` (the `UnknownUserError` case); a full login -> token ->
  session-resolution round trip finds the same active `User`; and a
  token signed for a `user_id` that no longer resolves in the Canon
  (removed or never existed) correctly resolves to no session rather
  than raising. All 10 passed.
- **`ast.parse`** on every new/touched file: `app/services/session.py`,
  `app/models/auth.py`, `app/services/auth_service.py`,
  `app/dependencies.py`, `app/routers/auth.py`,
  `app/routers/workspace_members.py`, `app/main.py`.
- **`npx tsc -b`** across the whole frontend -- zero errors, including
  the new `api/auth.ts`, `state/AuthContext.tsx`, `hooks/useAuth.ts`,
  `components/layout/AccountControl/AccountControl.tsx`, and every
  file `actor` was removed from.
- **Grep sweep** confirming no functional `actor` parameter remains in
  `api/workspaceMembers.ts` or `MembersPanel.tsx` (only doc-comment
  mentions of the old design).

Not yet verified (needs your machine): the four `/api/auth/*`
endpoints and the six rewired `workspace_members` endpoints through a
real running FastAPI server and browser -- specifically, that the
`samesite="none"; secure=True` cookie actually round-trips between
`localhost:517x` and `127.0.0.1:8001` in a real browser (the reasoning
above is based on documented Chromium/Firefox behavior for loopback
origins, not an observed request in this sandbox, which has no
network access and no installed browser).

```
pip uninstall numeria-forge -y && pip install ".[openai]"
cd apps/studio/backend && uvicorn app.main:app --reload --port 8001
cd apps/studio/frontend && npm run dev
```

If the cookie doesn't round-trip on your machine (sign-in appears to
succeed but `GET /api/auth/me` still shows signed out on reload),
check the browser's DevTools Application/Storage panel for the
`numeria_session` cookie under `127.0.0.1:8001` -- a browser or
extension that disables the loopback `Secure`-cookie exception would
be the most likely cause, not a bug in the token logic itself.
