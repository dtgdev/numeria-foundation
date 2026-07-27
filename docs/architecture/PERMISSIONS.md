# Permission Foundation (v0.81.0)

v0.78.0 ("Workspace Foundation") introduced `Workspace` and `Project`
but deliberately deferred identity: a Workspace's `owner_id` was a
plain string with no real `User` entity behind it, and every write
command assumed a single implicit operator. v0.80.0 ("Project
References") made that gap explicit in its own "Isn't" section:
"Referencing an entity doesn't grant or restrict access to it; that's
the planned v0.81 'Permissions' release."

This release answers who can act, and as what role -- without yet
answering *who is currently logged in* (that's the planned v0.83
"Authentication"). A real `User` Canon entity, a `WorkspaceMembership`
connecting a User to a Workspace with a role, and one centralized
authorization evaluator that every gated `forge` command calls instead
of comparing `membership.role == "owner"` inline.

## What this release is, and isn't

**Is:**
- Two new Canon entity types, `User` and `WorkspaceMembership`,
  registered the same way `Workspace`/`Project` were in v0.78.0.
- Five roles (owner, administrator, editor, reviewer, viewer) mapped
  to nine capabilities in exactly one place:
  `numeria_forge.permissions.roles.CAPABILITIES`.
- A central evaluator, `numeria_forge.permissions.can()`/`require()`,
  operating on a bare `Canon` -- no new dependency for the CLI
  commands that already load one.
- CLI enforcement on the mutation points that have a real, principled
  Workspace scope: `forge workspace member add/role/remove`,
  `forge project create`, `forge project reference add/remove`.
- `forge user create/list` and `forge permission check` -- authoring
  Users and querying the evaluator directly.
- `MembershipValidator`, catching unrecognized roles, duplicate active
  memberships, inactive-user-active-membership, and Workspaces with
  active members but no active Owner.
- A read-only "Members" card in Workspace Studio.
- The existing Owner (`dtgdev@gmail.com`) migrated into a real `User`
  + `WorkspaceMembership` (owner of `NUM-WS-000001`).

**Isn't (explicitly deferred):**
- **Authentication.** Nothing here proves *who is making a request* --
  every gated command takes an explicit `--as-user` (id or email) and
  trusts it. Automatic current-user identity (login, sessions, OIDC)
  is the planned v0.83 release.
- **A Permissions Studio UI.** Workspace Studio can only *see*
  membership (name, role, status) -- adding, removing, or changing a
  member's role from Studio is the planned v0.82 "Permissions Studio."
- **Enforcement on content generation/publishing.** `forge artwork
  generate/approve/publish`, `forge voice generate/approve/publish`,
  and `forge book/reel compile/export` are not gated in this release.
  Every one of those commands operates on entities (`Artwork`,
  `VoiceTake`, `Book`, `Reel`) that are currently globally-scoped
  Canon content with no `Workspace`/`Project` association at all --
  there is no principled "which Workspace does this belong to" answer
  to check a capability against without inventing one. Gating those
  commands honestly requires giving that content a real Workspace/
  Project scope first; until then, forcing a check here would either
  be a no-op (every Workspace passes) or arbitrary (which Workspace?).
  The nine capabilities this release defines already include
  `media.generate`/`media.approve`/`media.publish`/`compile.run` for
  exactly this future wiring.
- **Deleting a User.** `forge user create`/`forge user list` only --
  no `forge user delete`. Removing a User outright would orphan any
  `WorkspaceMembership` still pointing at it, exactly what
  `CrossReferenceIntegrityValidator` exists to catch. Deactivate via
  `--account-status inactive` at creation, or edit `entity.yaml`
  directly, matching how every other Canon entity's lifecycle is
  managed outside Studio's dedicated authoring flows.
- **Passwords, tokens, or authentication secrets in the Canon.** A
  `User` entity records identity (email, display name, status), never
  a credential. There is nothing to protect, encrypt, or rotate here
  because nothing secret is ever written.

## The entities

```yaml
id: NUM-USR-000001
name: Dawit Gebremichael
type: User
status: CANON
version: 1.0.0
slug: dawit-gebremichael
email: dtgdev@gmail.com
display_name: Dawit Gebremichael
account_status: active
```

```yaml
id: NUM-MEM-000001
name: Dawit Gebremichael -- owner of NUM-WS-000001
type: WorkspaceMembership
status: CANON
version: 1.0.0
slug: dawit-owner-of-numeria
user: NUM-USR-000001
workspace: NUM-WS-000001
role: owner
membership_status: active
```

### Why `status` stays `"CANON"` and the real lifecycle lives elsewhere

`SemanticValidator` (v0.14.0) requires every entity's `status` field
to equal `"CANON"`, Canon-wide, with no per-type exception -- it does
`for entity in canon:` with no type filter. The active/inactive/
suspended lifecycle a `User` or `WorkspaceMembership` genuinely needs
would collide with that if it reused `status` the way an earlier,
simpler design (and the brief's own illustrative YAML) suggested. This
release resolves that by keeping `status: CANON` universal and adding
a second, type-specific field for the real lifecycle: `account_status`
on `User`, `membership_status` on `WorkspaceMembership`. Every check
in this release that means "is this User/membership currently active"
reads the specific field, never `status`.

### Why `WorkspaceMembership` is a plain entity, not a governed relationship

v0.80.0's `PROJECT_REFERENCES` is a governed ontology relationship
(`source`/`target` `{id, type, name}` pointer dicts, registered in
`knowledge/ontology/relationship-types.yaml`, validated by the generic
`RelationshipValidator`). `WorkspaceMembership` deliberately isn't
built the same way: its `user`/`workspace` fields are bare-id strings,
and it carries its own mutable state (`role` can change, `membership_
status` can flip to `revoked`) the way `Artwork`/`VoiceTake` carry
review state -- closer to a first-class record than a structural graph
edge. Registering `User` (`NUM-USR`) and `WorkspaceMembership`
(`NUM-MEM`) in `PREFIX_BY_TYPE` gets `CrossReferenceIntegrityValidator`
(v0.33.0) checking that every `user`/`workspace` field resolves to a
real entity of the right type for free -- no new "does this reference
resolve" validator code was needed for that part.

## Roles and capabilities

Five roles: **owner**, **administrator**, **editor**, **reviewer**,
**viewer**. Nine capabilities, defined once in
`numeria_forge.permissions.roles.CAPABILITIES` and never duplicated
anywhere else in the codebase:

| Capability | owner | administrator | editor | reviewer | viewer |
|---|---|---|---|---|---|
| `workspace.read` (view workspace/project) | Yes | Yes | Yes | Yes | Yes |
| `canon.write` (create/edit Canon) | Yes | Yes | Yes | | |
| `media.generate` | Yes | Yes | Yes | | |
| `media.approve` | Yes | Yes | | Yes | |
| `media.publish` | Yes | Yes | | Yes | |
| `compile.run` (compilation/export) | Yes | Yes | Yes | Yes | |
| `project.manage` (projects/references) | Yes | Yes | Yes | | |
| `members.manage` | Yes | Yes | | | |
| `workspace.owner.change` | Yes | | | | |

The exact role names matter less than this table living in exactly
one place -- see "The central evaluator" below.

## The central evaluator

`numeria_forge.permissions` (`roles.py` + `service.py`):

```python
def can(canon: Canon, user_id: str, action: str, *, workspace_id: str) -> bool: ...
def require(canon: Canon, user_id: str, action: str, *, workspace_id: str) -> None: ...
```

`can()` never raises -- `False` covers every failure mode (unknown
user, inactive account, no membership, revoked membership,
unrecognized action, insufficient role) uniformly. `require()` is the
raising counterpart every gated `forge` command actually calls,
raising `PermissionDenied` with a stable `code`:

- `permissions.denied.user-not-found`
- `permissions.denied.user-inactive`
- `permissions.denied.not-a-member`
- `permissions.denied.unknown-action`
- `permissions.denied.role-insufficient`

No command in this release compares `membership.role == "owner"`
inline. Every gated command calls `require(canon, actor, action,
workspace_id=...)` and reacts to `PermissionDenied` -- "Roles map to
capabilities in one place," exactly as specified.

`resolve_user(canon, identifier)` accepts either a `NUM-USR-######`
id or an email address (id match tried first, email match falls back
to a full scan) -- every CLI surface in this release (`--as-user`,
`forge workspace member add`'s user argument, `forge permission check
--user`) accepts either, matching this release's own examples, which
use email throughout.

Deliberately operates on a bare `Canon`, not `KnowledgeQuery`/
`CanonicalKnowledgeModel` -- `WorkspaceMembership` being a plain entity
type (not a governed relationship) means nothing here needs graph
traversal, and most CLI write commands already load a `Canon` via
`CanonLoader` for their own pre-write checks. Requiring a full
ontology/graph build just to ask "is this user allowed to do this"
would be a needless, slower dependency for every caller.

## Enforcement boundary and backward compatibility

Gated in this release: `forge workspace member add/role/remove`,
`forge project create`, `forge project reference add/remove`. Every
one of these already had a genuine, principled Workspace scope before
this release existed (a Project always belongs to exactly one
Workspace; a membership always targets exactly one).

**Opt-in, not automatic.** A Workspace with zero declared active
`WorkspaceMembership` entities is treated as "hasn't adopted the
permission system yet" and stays fully ungated -- `forge project
create --workspace NUM-WS-000001` (no `--as-user`) keeps working
exactly as it did in v0.78.0/v0.80.0. The moment a Workspace declares
its first member, every subsequent write against it requires an
authorized `--as-user`. This is the same precedent v0.78.0 set for
`KnowledgeQuery.in_project()`'s unchanged broad default and v0.80.0
preserved for it again -- "nothing breaks until you opt in," now
extended to permissions.

**Bootstrap rule.** The very first membership declared for a
Workspace needs no `--as-user` (there is no one yet to authorize
against), but it must be declared `--role owner` -- a Workspace can
never end up with members and no Owner. Every membership after the
first requires `--as-user` to hold `members.manage`.

**Ownership transfer.** Changing a membership's role *to* `owner`, or
demoting someone *from* `owner`, requires `--as-user` to hold
`workspace.owner.change` specifically (owner-only) -- distinct from
the `members.manage` capability (owner/administrator) used for
ordinary add/remove/role-change. "Only an Owner can transfer
ownership."

**Final-owner protection.** A Workspace's sole active Owner can never
be demoted or removed, by anyone, including themselves -- transfer
ownership to someone else first. Enforced identically by both `forge
workspace member role` and `forge workspace member remove`.

**Revocation, not deletion.** `forge workspace member remove` rewrites
the membership's `entity.yaml` with `membership_status: revoked`
rather than deleting the file -- unlike `forge project reference
remove` (v0.80.0), which does delete its relationship file. A
membership's history is worth keeping as an audit trail; a reference
is meant to be cheap and reversible either way.

## CLI

```
forge user create <email> --display-name "..." [--account-status active] [--json]
forge user list [--json]

forge workspace member list <workspace> [--json]
forge workspace member add <workspace> <user> --role editor [--as-user ...] [--json]
forge workspace member role <workspace> <user> reviewer --as-user ... [--json]
forge workspace member remove <workspace> <user> --as-user ... [--json]

forge project create <name> --workspace <workspace> [--as-user ...] [--json]
forge project reference add <project> <entity> [--as-user ...] [--json]
forge project reference remove <project> <entity> [--as-user ...] [--json]

forge permission check --user <id-or-email> --workspace <workspace> --action <capability> [--json]
```

`forge permission check` never mutates anything -- it's a read of the
same evaluator every gated command calls internally, useful for
scripting (exit code 0 if allowed, 1 if denied, matching `forge
validate`'s own convention) and for a person checking their own access
before running something that writes.

## The validator

`MembershipValidator` (`domain/canon/validation/permissions.py`),
registered as `canon.permissions` with `dependencies=
("canon.cross-reference-integrity",)` (mirroring `ProjectReference
Validator`'s `canon.relationships` dependency from v0.80.0, so bare-id
resolution runs first). It deliberately does not re-check that `user`/
`workspace` resolve to real entities of the right type --
`CrossReferenceIntegrityValidator` already covers that once `User`/
`WorkspaceMembership` are registered in `PREFIX_BY_TYPE`. It adds four
checks specific to this release's authorization semantics:

- **`canon.permissions.unrecognized-role`** (ERROR) -- `role` isn't
  one of the five recognized roles. Safe by construction (`role in
  CAPABILITIES[action]` is simply never true for a typo, so a
  mistyped role silently denies everything rather than granting
  anything) but confusing; flagging it directly is more honest than
  letting it fail silent.
- **`canon.permissions.duplicate-active-membership`** (ERROR) -- the
  same User has more than one *active* membership on the same
  Workspace. `active_membership()` returns the first match it finds,
  so a duplicate would make the second one silently invisible to
  every permission check.
- **`canon.permissions.inactive-user-active-membership`** (WARNING) --
  an active membership whose User is not `account_status: active`.
  Not itself unsafe (`role_for()` already refuses to grant anything
  through an inactive User) but usually means someone forgot to revoke
  a membership when deactivating the account.
- **`canon.permissions.workspace-without-active-owner`** (ERROR) -- a
  Workspace has at least one active membership but zero active
  Owners. Deliberately scoped to Workspaces that have opted into the
  membership system at all (same "nothing breaks until you declare a
  member" stance as everywhere else in this release) -- a Workspace
  with zero memberships is not flagged.

Registered in `CanonValidatorRegistry`, `default_enabled=True`. The
default pipeline is now 22 active validators (33 registered in total).

## Studio

Workspace Studio's `WorkspaceDetail` gained two read-only fields,
`owners` and `members` (each a list of `MemberRef`: user id, display
name, email, role, membership status), populated by
`workspace_studio_service.py`'s new `_members()` helper -- resolves
each `WorkspaceMembership`'s `user` bare-id to a real `User` for
display, includes both active and revoked memberships (sorted by
membership id) so Studio can honestly show history, not just current
state. `WorkspaceOverview.tsx` renders these as a new "Members" card
between the header and "Projects" cards -- role and status badges per
member, with an empty state pointing at `forge workspace member add`
when nothing has been declared yet.

No write endpoints were added -- `workspace_studio`'s router already
had exactly five read-only `GET` endpoints and none that mutate
anything, so "Studio API enforcement" for this release meant surfacing
member/owner data on existing reads, not gating writes that don't
exist yet. Adding, removing, or changing a member's role from Studio
is the planned v0.82 "Permissions Studio."

## Migration

The existing implicit Owner was migrated into real entities so
existing single-user workflows keep working through an actual
identity rather than an assumption:

- `NUM-USR-000001` (`dtgdev@gmail.com`, Dawit Gebremichael,
  `account_status: active`)
- `NUM-MEM-000001` (owner of `NUM-WS-000001`, `membership_status:
  active`)

`NUM-WS-000001`'s Workspace now has one active membership declared,
which means (per the opt-in design above) it has adopted the
permission system -- write commands against it now require an
authorized `--as-user`. Every other Workspace with zero declared
memberships remains fully backward-compatible and ungated.

## Roadmap

- **v0.81 -- Permission Foundation** (this release): User, membership,
  roles, capabilities, central evaluator, enforcement on the
  Workspace/Project mutation surface.
- **v0.82 -- Permissions Studio**: Members UI (add/remove/change
  role), invitations presentation.
- **v0.83 -- Authentication**: login, sessions, OIDC, and automatic
  current-user identity -- replacing every `--as-user`/acting-user
  parameter this release requires explicitly with a resolved "who is
  actually making this request."

## Verification

This sandbox has no network access, so `pytest` and the real `typer`-
based CLI couldn't be executed directly here -- the same constraint
every release since v0.76.0 has hit. What was verified:

- **Every touched/new `.py` and `.tsx`/`.ts` file** parses cleanly
  (`ast.parse` / `tsc -b`, the latter with zero errors across the
  whole frontend).
- **`numeria_forge.permissions.service`** (`tests/permissions/
  test_service.py`, 14 tests): the full five-role x nine-capability
  matrix (owner passes every capability; editor can `canon.write`/
  `media.generate` but not `media.approve`/`media.publish`; reviewer
  can approve/publish but not `canon.write`; viewer can only
  `workspace.read`); `resolve_user()` by both id and email; non-member,
  inactive-user, revoked-membership, and wrong-workspace all correctly
  denied; every `PermissionDenied` code path. Run directly against
  the real `numeria_forge.permissions` package (no mocks).
- **`MembershipValidator`** (`tests/domain/canon/validation/
  test_permissions.py`, 9 tests): no memberships (silent), a single
  active Owner (clean), an unrecognized role (error, isolated from the
  no-active-owner check by seeding a real Owner alongside it),
  duplicate active memberships (error on each), a revoked duplicate
  (not flagged), inactive-user-active-membership (warning), a
  Workspace with members but no Owner (error), a Workspace with zero
  memberships (correctly not flagged), and a revoked former-Owner no
  longer counting toward the Workspace being "owned." Run directly
  against the real `MembershipValidator`.
- **The CLI command bodies** (`tests/test_cli_permissions.py`, a real
  `typer.testing.CliRunner`-based pytest file for the user's machine,
  covering `forge user create/list`, `forge workspace member add/
  role/remove/list` bootstrap/gating/ownership-transfer/final-owner
  scenarios, `--as-user`-gated `forge project create`/`reference add/
  remove`, and `forge permission check`) -- since `typer` isn't
  installed in this sandbox, every scenario in that file was also
  reimplemented standalone against the exact same underlying pieces
  the real commands call (`CanonLoader`, `write_entity`/
  `next_entity_id`/`slugify`, `numeria_forge.permissions.require`/
  `can`/`resolve_user`) with no typer/rich imports. All 19 scenarios
  passed: user create + duplicate-email rejection; bootstrap
  (first member must be owner, no `--as-user` needed); second member
  requires `--as-user`; editor denied from adding members
  (`role-insufficient`); owner changing a member's role; administrator
  denied from demoting an owner (`workspace.owner.change` required);
  an owner demoting a co-owner when two owners exist; a sole owner
  blocked from self-demotion and self-removal; a non-owner member
  removed cleanly by an owner; `_guard()`'s backward-compatible no-op
  on a zero-membership Workspace; `_guard()` requiring `--as-user`
  once members exist; and a viewer denied by `_guard()`.
- **Real repository check**: `User`/`WorkspaceMembership` registered
  in the real `PREFIX_BY_TYPE`/`REQUIRED_FIELDS_BY_TYPE`; the real
  `NUM-USR-000001`/`NUM-MEM-000001` migration entities load and
  produce zero `canon.permissions`/`canon.semantic`/`canon.law-1`
  diagnostics; the default validator pipeline runs clean against the
  real Canon at 22 active validators (33 registered).

Not yet verified (needs your machine): `forge user`/`forge workspace
member`/`forge permission check`/`forge project ... --as-user` through
the real Typer CLI, and a visual check of the new "Members" card in a
running Studio.

```
pip uninstall numeria-forge -y && pip install ".[openai]"
forge user list
forge workspace member list NUM-WS-000001
forge permission check --user dtgdev@gmail.com --workspace NUM-WS-000001 --action media.publish
```
