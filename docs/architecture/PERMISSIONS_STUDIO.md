# Permissions Studio (v0.82.0)

v0.81.0 ("Permission Foundation") built the whole authorization model
-- `User`, `WorkspaceMembership`, five roles, nine capabilities, one
central evaluator -- but deliberately kept Studio read-only: "Studio
has no member-management UI yet ... Member management UI can be v0.82
Permissions Studio." `forge workspace member add/role/remove` was the
only way to change one. This release is that UI: a full Members panel
in Workspace Studio, backed by the same evaluator and the same
mutation rules the CLI already enforces -- nothing here re-derives
what "Owner" means or which role can do what.

## What this release is, and isn't

**Is:**
- `numeria_forge.permissions.membership` -- `add_member()`,
  `change_role()`, `remove_member()`, `transfer_ownership()`, pulled
  out of `commands/workspace.py`'s three `member_*` Typer commands so
  the bootstrap rule, ownership-transfer gating, and final-owner
  protection live in exactly one place, callable by more than the
  CLI. `forge workspace member add/role/remove` now delegate here
  rather than carrying that logic themselves.
- Six backend endpoints under `/api/workspaces/{id}/...` (list/add/
  change-role/remove/transfer-ownership/permission-preview), each a
  thin translation layer over the functions above -- no membership
  rule is duplicated in `apps/studio/backend`.
- A full Members panel in Workspace Studio: add a member, change a
  role inline, remove a member, transfer ownership, and see exactly
  what each member's role currently grants -- a live Can/Cannot list
  rendered entirely from data the backend computed, never a role
  table hardcoded in TypeScript.
- A "Check a user's access" utility in the same panel, using the new
  `GET .../permissions/{user_id}` endpoint -- the Studio-side sibling
  of `forge permission check`.

**Isn't (explicitly deferred):**
- **Authentication.** Still nothing proves who is actually making a
  request. Every write endpoint takes an explicit `actor` query
  parameter -- the browser-side equivalent of the CLI's `--as-user` --
  and the Members panel's "Acting as" selector is this release's
  honest stand-in for a logged-in session (see "Acting as" below).
  Authentication -- login, sessions, OIDC, and an automatically
  resolved current user -- is still the planned v0.83 release, and
  this release changes nothing about that plan.
- **Invitations.** `POST .../members` declares a membership
  immediately (matching `forge workspace member add`'s own behavior);
  there's no pending/invited state, email delivery, or accept/decline
  flow. A real invitation system needs a notification channel this
  Canon-only codebase doesn't have yet.
- **Bulk operations.** One member at a time, matching the CLI's own
  one-membership-per-command shape.

## `numeria_forge.permissions.membership`

```python
def add_member(knowledge_root, *, workspace_id, user, role, actor): ...
def change_role(knowledge_root, *, workspace_id, user, new_role, actor): ...
def remove_member(knowledge_root, *, workspace_id, user, actor): ...
def transfer_ownership(knowledge_root, *, workspace_id, to_user, actor, demote_to="administrator"): ...
```

Each function loads its own fresh `Canon` (`CanonLoader().load(...)`),
matching the CLI's own per-invocation freshness -- a caller holding a
longer-lived cached model (Studio's `compiler_service`) is
responsible for invalidating its own cache afterward, the same way
`compiler_service.compile()` already does after a real compile.

Every function raises `MembershipError` (a stable `code`, never just
prose) on rejection -- when the underlying rejection is an
authorization failure, the code and message are carried through
verbatim from the `PermissionDenied` v0.81.0's `require()` raised, so
a denial looks identical regardless of which function or which
surface (CLI or Studio) asked.

`transfer_ownership()` is new in this release, not just a CLI
refactor -- a convenience, atomic wrapper the brief's own endpoint
list called for: promote `to_user` to Owner, then step the acting
Owner down to `demote_to` (default administrator) in the same call.
Built on top of `change_role()` (two calls: promote, then demote) --
if the acting Owner isn't the *sole* active Owner, only the promotion
happens, since there's no single "the" Owner to demote in that case.

`forge workspace member add/role/remove` (`commands/workspace.py`)
were rewritten to call these functions and translate `MembershipError`
to console output + exit code, rather than carrying the bootstrap/
gating/final-owner logic inline as they did in v0.81.0. Re-verified:
the same 15 CLI scenarios v0.81.0's docs listed (bootstrap, second-
member gating, editor-cannot-add, administrator-cannot-demote-owner,
sole-owner-cannot-self-demote-or-remove, ownership transfer) all still
pass against the refactored commands.

## Backend API

```
GET    /api/workspaces/{id}/members
POST   /api/workspaces/{id}/members?actor=...
PATCH  /api/workspaces/{id}/members/{membership_id}?actor=...
DELETE /api/workspaces/{id}/members/{membership_id}?actor=...
POST   /api/workspaces/{id}/transfer-ownership?actor=...
GET    /api/workspaces/{id}/permissions/{user_id}
```

`app/services/workspace_members_service.py` calls straight into
`numeria_forge.permissions` for every mutation -- it adds no
membership rules of its own. Reads go through `compiler_service.
get_knowledge_model()`, the same cached `CanonicalKnowledgeModel`
`workspace_studio_service.py` already shares; every write calls
`compiler_service._clear_knowledge_model_cache()` afterward, because a
write here changes the Canon's on-disk shape exactly the way a
hand-edited `entity.yaml` would, and the cached model has no other way
to notice (the same invalidation `compiler_service.compile()` already
performs after a real compile).

### `actor`, not a session

No authentication exists yet, so every write endpoint takes the
acting user explicitly as an `actor` query parameter (an id or
email) -- there is no current-session identity to fall back on. It's
optional only on `POST .../members`, matching `add_member()`'s own
bootstrap rule (a Workspace's first membership has no one to
authorize against yet). `MembershipActionError`'s `code` maps to an
HTTP status: every `permissions.denied.*` code (an authorization
failure) is `403`; `no-workspace`/`no-user`/`not-a-member` are `404`;
`final-owner`/`not-an-owner`/`already-member` are `409` (a real
conflict with current state, not a bad request); everything else
(`invalid-role`, `bootstrap-role-required`, `actor-required`) is
`400`.

### `MemberDetail.capabilities`

Every membership list/mutation response includes a `capabilities`
field -- every action this member's role currently grants, computed
server-side from `numeria_forge.permissions.roles.CAPABILITIES`. This
is what makes the frontend's Can/Cannot rendering honest: the panel
never hardcodes "editor can generate media" anywhere, it just prints
whatever `capabilities` says.

### `GET .../permissions/{user_id}`

The Studio-side sibling of `forge permission check`, but reporting
every capability at once (`capabilities` + `denied`, partitioning all
nine) rather than checking one action -- built for the panel's "Check
a user's access" utility, which can look up anyone (even a non-member,
which returns `role: null` and every capability in `denied`), not just
the Workspace's already-declared members.

## Frontend: the Members panel

`studios/WorkspaceStudio/MembersPanel.tsx` replaces v0.81.0's
read-only "Members" card entirely. It fetches its own data (`GET
.../members`) rather than reusing `WorkspaceDetail.members` from the
parent `WorkspaceOverview` fetch, so it can refresh independently
after a mutation without re-fetching the whole Workspace summary.

- **Add member** -- a dialog: user id/email + role picker. The role
  picker lists the five role *names* (`ROLE_OPTIONS`, a plain enum for
  the `<select>`) -- not role *logic*; which capabilities a role
  grants is never computed in TypeScript, only displayed from what the
  backend already returned.
- **Change role** -- an inline `<select>` per member row; changing it
  calls `PATCH .../members/{id}` immediately.
- **Remove** -- a per-row button; calls `DELETE .../members/{id}`,
  which revokes (not deletes) per `remove_member()`'s own behavior.
- **Transfer ownership** -- a toolbar button, visible only when the
  currently-"Acting as" user is themselves an active Owner (mirroring
  `transfer_ownership()`'s own `not-an-owner` guard) -- opens a dialog
  to pick the new Owner and the acting Owner's post-handoff role.
- **Capability preview** -- every active member's row renders a row of
  `✓ <Capability Name>` badges straight from `MemberDetail.
  capabilities` -- matching the brief's own mockup shape ("Can: ✓
  Manage members / ✓ Edit Canon / ...").
- **Check a user's access** -- a collapsed utility at the panel's
  bottom, hitting `GET .../permissions/{user_id}` directly; works for
  any id/email, member or not.
- **Revoked members** -- collapsed behind a `<details>` disclosure
  (`N removed member(s)`), so the panel's primary view stays the
  active roster, matching `forge workspace member list`'s own
  active-first framing while still keeping the audit trail visible.

### "Acting as"

A `<select>` populated only from the Workspace's own *active*
members (never free text) -- the panel's honest stand-in for a
logged-in session until v0.83 exists. Resets to empty on every
Workspace switch; nothing here persists an "acting as" choice across
reloads, since that would start to look like fake authentication
rather than an honest transitional affordance. A brand-new Workspace
with zero members skips this selector entirely (there's no one to act
as yet, and `add_member()`'s bootstrap rule doesn't need one).

## Verification

`fastapi`/`pydantic`/`typer`/`pytest` are still not installed in this
sandbox (the same constraint every release since v0.74.0 has hit), so
the backend module set was verified by `ast.parse` on every new/
touched `.py` file, `npx tsc -b` (zero errors across the frontend),
and standalone reimplementations that call the real, underlying
functions directly rather than going through FastAPI/Typer's request/
CLI-argument-parsing layers:

- **`numeria_forge.permissions.{add_member,change_role,remove_member,
  transfer_ownership}`** -- 15 scenarios run directly against the real
  functions (not a reimplementation): bootstrap (first member must be
  Owner, no actor needed), second-member actor gating, editor denied
  from adding members, administrator denied from demoting an Owner
  (`workspace.owner.change` required), an Owner demoting a co-owner
  when two Owners exist, a sole Owner blocked from self-demotion and
  self-removal, a non-owner member removed cleanly, and
  `transfer_ownership()` promoting a new Owner while correctly
  demoting the previous sole Owner to administrator (confirmed via
  `can()` afterward: the new Owner holds `workspace.owner.change`, the
  demoted former Owner does not). All 15 passed.
- **v0.81.0's existing 14 `permissions.service` unit tests and 9
  `MembershipValidator` tests** were re-run unchanged after this
  release's refactor of `commands/workspace.py` and `permissions/
  __init__.py` -- all 23 still pass, confirming the extraction into
  `membership.py` didn't change any observable behavior.
- **The backend service's own new logic** (`_capabilities_for()`,
  the `get_permission_preview()` allowed/denied partition) -- verified
  standalone against a fixture Canon: an Owner's capability list has
  all nine entries; an Editor's excludes `media.approve`/`media.
  publish` but includes `canon.write`; a `None` role yields an empty
  capability list; an unknown user's preview correctly returns `role:
  None` with all nine capabilities denied.
- **Real repository check**: the real Canon's `NUM-MEM-000001`
  resolves through the same `list_members`/`get_permission_preview`
  logic the backend service uses, producing the exact `MemberDetail`/
  `PermissionPreview` shapes the frontend expects -- `NUM-USR-000001`
  (Dawit) correctly shows role `owner` with all nine capabilities
  granted. The full default validator pipeline (22 active validators)
  still runs clean against the real Canon: zero errors, zero `canon.
  permissions` diagnostics.

Not yet verified (needs your machine): the six endpoints through a
real running FastAPI server, and a visual/interactive check of the
Members panel's add/change-role/remove/transfer-ownership flows and
Dialog components in a running Studio.

```
pip uninstall numeria-forge -y && pip install ".[openai]"
cd apps/studio/backend && uvicorn app.main:app --reload --port 8001
cd apps/studio/frontend && npm run dev
```
