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

## Canon Write Access Hardening, Phase A-1 (local use)

The Studio is still **owner-only and local**. Sign-in is still ID-only, so
the identity it gives is an **unverified local session identity**; Goal B
(real authentication) has to land before anyone else uses the Studio or it
is exposed beyond `127.0.0.1`. What A-1 adds, in `app/core/`:

- **`cross_site.py`: the cross-site check (A3) and the local-only boundary (A8).**
  A plain ASGI middleware inside CORS. Every write request (`POST`, `PUT`,
  `PATCH`, `DELETE`) must carry an `Origin` that exactly matches a Studio
  origin (`http://localhost:5173`–`5175`, `http://127.0.0.1:5173`–`5175`,
  plus `NUMERIA_STUDIO_EXTRA_ORIGINS`, which must itself list only loopback
  origins or the backend won't start). It also needs `X-Numeria-Request: 1`
  and no `Sec-Fetch-Site: cross-site`. A missing `Origin` or `Origin: null`
  is refused. Every request, reads included, must arrive on loopback with
  a loopback `Host` naming the backend's own port, which blocks DNS
  rebinding. Refusals are `403 {"code": "cross_site_refused"}` and the route
  never runs. CORS allows only the headers the Studio sends. The backend
  refuses to start on a non-loopback `--host`, or with `NUMERIA_MULTI_USER`
  set.
- **`canon_guard.py`: the Canon write guard (A1, A9).** Every Canon-writing
  route declares `dependencies=[canon_write_guard("<capability>")]`. The
  guard requires a session (`401 sign_in_required`, "Sign in to make
  changes.") and Canon access set up (`503 canon_access_not_configured`).
  It then requires the capability **in the governing workspace**
  (`canon.governing_workspace` in `numeria.yaml`, D13), or refuses with
  `403 permission_denied`, "You don't have permission to …". The workspace
  a client sends never decides Canon-write permission, so the old
  `X-Numeria-Workspace` header (D11) is gone. The member routes check
  sign-in and setup here, and leave `members.manage` /
  `workspace.owner.change` to `numeria_forge.permissions.membership`, in
  the workspace being changed.
- **Fail-closed writes (A2).** The middleware opens a request gate for each
  request (`numeria_forge.integrity.request_gate`). Inside a request,
  `CanonWrite` refuses to start unless the guard authorized it, so an
  unguarded route ends in `500 canon_write_unguarded` and writes nothing.
  The CLI, worker and recovery run outside any request and are unaffected.
- **Attribution (A7).** Routes that record a person (`approved_by`,
  `released_by`) take it from the guard's session and ignore the request
  body. The record is marked `<field>_identity: local-unverified`. CLI
  `forge agents run` without `--as-user` records the OS user, marked
  `local-os-user`.
- **`route_registry.py`** lists every mutating route: the 73 Canon-writing
  routes with their capability, and the 21 others with a reason and
  capability. `tests/test_route_registry.py` fails the build on an
  unregistered, unguarded or wrongly-guarded route, and on any route the
  call graph shows can reach a Canon write without being registered.
- **Studio:** `src/api/studioFetch.ts` adds `X-Numeria-Request: 1` and the
  session cookie to every request to the backend.
  - **Access check:** `GET /api/auth/canon-access` is loaded once into
    `CanonAccessProvider` (`src/state/CanonAccessContext.tsx`). It drives
    the "Sign in to make changes" / "You don't have permission to …"
    notice beside the account control.
  - **Write controls:** every control that can trigger a Canon write
    declares the capability its route needs: `Button requires="…"`,
    `NativeWriteButton`, or `{...writeAccess.control("…")}` for inputs
    and selects. The control is disabled, with the reason as its tooltip,
    while access is still loading, if it can't be checked, or when the
    session lacks the capability.
  - **Checks:**
    - `tests/write-controls.test.mjs` fails the build if a screen calls a
      Canon-writing API function from an ungated control, or gates it with
      the wrong capability;
    - `e2e/write-controls.spec.ts` checks the signed-out, viewer, editor,
      owner and still-loading states in the browser.
- **No spending in tests (C4):**
  - **Keys:** a test run with a provider key fails at start-up.
  - **Network:** non-loopback connections are blocked.
  - **AI:** `import anthropic` gets the local stand-in
    `numeria_forge.testing.ai_double` for the whole backend test run. It
    answers forced tool calls from the tool's own schema, records every
    call, and accepts only its sentinel key.
  - **Image and voice:** these run on the placeholder providers.
- **Route success:** `tests/test_route_success.py` walks all 73
  Canon-writing routes as the owner, with valid synthetic bodies. Each
  step asserts a 2xx, the expected result and a Canon change. The job
  route is the exception: it asserts a queued job record, because queuing
  doesn't write Canon.

## Canon Write Access Hardening, Phase B-1: passkeys

Sign-in can now **prove who someone is** with a passkey (Face ID, Touch ID,
Windows Hello or a security key), and sessions live on the server, where
they can be ended one by one. Plan: `claude/features/canon-write-access-goal-b-b1-passkeys-plan.md`
(D14: passkeys, decided 2026-12-21). The Studio stays local-only: multi-user
mode still refuses to start until B2 exists.

- **Where things are kept** (`numeria_forge.auth_store`, P1): `var/auth/` in the
  checkout, git-ignored, never Canon. `credentials/` holds each passkey's public
  key, counter and label; `sessions/` holds sessions by the SHA-256 of their
  token (the token itself is never stored); `challenges/` and `enrolment/` hold
  single-use challenges (5 minutes) and hashed set-up codes (15 minutes). Files
  are 0600, written atomically under one lock. Losing `var/auth/` only means
  signing in again and re-enrolling.
- **Sessions** (`app/services/session.py`, P4): a random token in the cookie
  `numeria_session`, `HttpOnly; Secure; SameSite=Strict; Path=/api`. They end
  after 12 hours idle or 7 days at most, on sign-out (server-side), when their
  passkey is removed, when the User stops being active, or by
  `forge auth sessions revoke`. The old signed tokens no longer work, so
  everyone signs in once more.
- **Same site** (P5): passkeys belong to a site name, and an IP address can't be
  one, so they belong to `localhost`. The Studio's default API address is now
  `http://localhost:8001` (was `127.0.0.1:8001`). With both on `localhost` the
  cookie can be `SameSite=Strict`. **If you set `VITE_NUMERIA_API_BASE_URL`,
  use `localhost`, not `127.0.0.1`,** and open the Studio at
  `http://localhost:5173`; otherwise the browser won't send the session cookie.
- **Passkeys** (`app/services/passkey_service.py`, py_webauthn): user
  verification required, discoverable credentials (no user name to type),
  `none` attestation. Each challenge is taken out of the store before the
  signature is checked, so a response can't be replayed. A counter that goes
  backwards refuses the sign-in and flags the passkey.
- **The first passkey** (P3) needs a one-time code from the local CLI:
  `forge auth enrol --user NUM-USR-000001`, then "Sign in" → "Set up a passkey"
  in the Studio. Another passkey can be added from "Passkeys & sessions" within
  5 minutes of a passkey sign-in. `forge auth passkeys list|revoke` and
  `forge auth sessions list|revoke [--user …|--all]` handle lost devices.
- **Modes** (P2), `numeria.yaml`:

  ```yaml
  auth:
    mode: id-only   # default: ID-only sign-in still offered, marked unverified
    # mode: passkey # passkeys only; /api/auth/login and /api/auth/users answer 404
  ```

  Multi-user mode always means passkeys, and needs `auth.rp_id` (the Studio's
  host) and `auth.origins` (its https origins); it still refuses to start
  because B2 isn't built (A8).
- **Attribution** (A7): writes through a passkey session are marked
  `<field>_identity: authenticated`; ID-only sessions stay `local-unverified`.
  `GET /api/auth/canon-access` reports `identity` and `signed_in_with`.
- **Routes** (all in the registry; mutating ones get the cross-site check):
  `GET /api/auth/config`, `POST /api/auth/passkey/options|verify`,
  `POST /api/auth/passkey/register/options|verify`, `GET /api/auth/sessions`,
  `DELETE /api/auth/sessions/{id}`, `GET /api/auth/passkeys`,
  `DELETE /api/auth/passkeys/{id}`.
- **Tests:** `tests/test_passkeys.py` (a software authenticator,
  `tests/soft_authenticator.py`), `packages/numeria-forge/tests/test_auth_store.py`,
  and `e2e/passkeys.spec.ts` (Chromium's virtual authenticator). No real device
  or network.
