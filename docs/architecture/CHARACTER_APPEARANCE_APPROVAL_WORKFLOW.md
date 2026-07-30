# Character Appearance Approval & Publishing Workflow (v1.8.0 / v1.8.1)

Every `CharacterAppearance` bible created since v1.2.0 has lived
straight in `CANON` -- there was no Draft state, no approval gate, and
no way to revise a published bible without editing it in place. That
worked while the Foundation had one proof-of-concept record per
character, but it breaks down the moment more than one person can
touch an Appearance Bible: nothing stopped an unreviewed edit from
silently governing every future portrait, and nothing recorded who
signed off on a bible or when. NUM-APPEAR-001 closes that gap with an
explicit `Draft -> Approve -> CANON` lifecycle, mirroring the
`is_default`/multi-record pattern `CharacterReferenceSet` (v1.5.0)
already established for "several CANON records per Character, exactly
one governs by default."

## Lifecycle

A `CharacterAppearance` now carries three fields beyond the v1.6.8
schema: `is_default: bool` (which CANON record governs portrait
generation for its Character), `revision: int` and
`previous_revision_id: str | None` (only present on records created by
`create_revision()` -- see below). `status` is still just `DRAFT` or
`CANON`; there's deliberately no third "archived" status. A superseded
revision stays `status: CANON` forever, with `is_default` flipped to
`false` -- "Archived Canon," never demoted, always inspectable, the
same distinction the spec itself draws between "Current Canon" and
"Archived Canon."

`packages/numeria-forge/src/numeria_forge/appearance/workflow.py` is
the new module that owns every state transition:

- **`validate_for_approval(appearance_id, *, canon)`** -- read-only,
  returns a tuple of `ApprovalDiagnostic(code, message)`. Checks the
  record has a `character` pointer, every field in
  `REQUIRED_GOVERNED_FIELDS` is non-empty, `height` (if set) is a
  recognized category, and -- the one check that reaches across
  records -- no *other* CANON+`is_default: true` sibling exists for
  the same Character unless it's this record's own
  `previous_revision_id` (AC-3, AC-7).
- **`approve_appearance(*, knowledge_root, appearance_id, approved_by,
  change_summary=None)`** -- hard-gated on `status == DRAFT` and
  `validate_for_approval()` returning zero diagnostics; raises
  `AppearanceWorkflowError` (with a `.code` of `appearance.not-draft`
  or `appearance.approval-validation-failed`) otherwise. On success,
  writes `status: CANON`, computes `is_default` (`true` if this
  revises the Character's current default, or if it's the Character's
  first-ever CANON appearance), writes an `approval` audit block
  (`approved_by`, `approved_at`, `revision`, optional
  `change_summary` -- AC-8), and -- if it supersedes a previous
  default -- flips that record's `is_default` to `false` in the same
  call (AC-7).
- **`create_revision(*, knowledge_root, appearance_id)`** -- the only
  way to edit a published bible (AC-6). Hard-gated on `status ==
  CANON`; raises `AppearanceWorkflowError` (code
  `appearance.not-canon`) otherwise. Writes a brand-new
  `CharacterAppearance` entity: every governed field copied from the
  CANON original, `status: DRAFT`, `revision` incremented,
  `previous_revision_id` pointing back at the original. The original
  is never touched -- still `CANON`, still resolvable, until/unless
  the new revision is itself approved. The new record's `slug` is
  `{name}-revision-{n}`, not a bare re-slugified name, because two
  `CharacterAppearance` records for the same Character otherwise
  collide on slug the moment a second revision exists --
  `DuplicateSlugValidator` catches this as an ERROR (see Bugs below).
- **`revision_history(appearance_id, *, canon)`** -- walks
  `previous_revision_id` back to the root, then forward to any newer
  revisions, returned in `revision` order (AC-8, feeds the Studio's
  Version History panel).

## Resolution stays backward compatible

`numeria_forge.appearance.find_appearance_for_character()` is now a
two-tier lookup, in order: (1) if exactly one CANON candidate for the
Character has `is_default: true`, return it; (2) if there's ambiguity
among multiple `is_default: true` candidates, return `None`; (3)
otherwise fall back to the pre-v1.8.0 rule -- if there's exactly one
CANON candidate at all (regardless of `is_default`, which simply won't
be present on a pre-v1.8.0 record), return it. Tier 3 is what lets
`NUM-APPEAR-000001` (Detective Derivative, CANON since v1.2.0, no
`is_default` field, never migrated) keep resolving correctly today --
AC-10, verified directly against the real record (see Verification).

`resolve_character_appearance()` itself is untouched: it already
raised on a non-`CANON` `status`, so a Draft bible was never
resolvable even before this release. What's new is that
`find_appearance_for_character()` (the thing `artwork.pipeline` and
the Studio's creative-brief resolver actually call) now correctly
distinguishes "no CANON bible exists" from "a CANON default exists but
a newer Draft revision is pending approval" -- the latter is what
drives the Diagnostics panel below (AC-4).

## Studio: Draft vs. Canon actions

`apps/studio/backend/app/services/character_appearance_service.py`
replaces the old single `publish_character_appearance()` with four
workflow-shaped methods (`validate_appearance_approval`,
`approve_character_appearance`, `create_appearance_revision`,
`get_appearance_history`), and `update_character_appearance()` now
raises `CharacterAppearanceCanonImmutableError` (-> HTTP 409) if the
target is already `CANON` -- a published bible can never be edited in
place, full stop (AC-1). The router
(`apps/studio/backend/app/routers/character_appearance.py`) exposes
this as `GET .../validate-approval`, `POST .../approve`, `POST
.../create-revision` (201), and `GET .../history`, translating
`AppearanceWorkflowError` into HTTP 400 with `{code, message}`.

`CharacterAppearanceStudio.tsx` renders the two states from the spec
exactly (AC-2, AC-9): a **Draft** record shows enabled **Save** and
**Approve** (Approve disabled while any approval diagnostic is
outstanding) and a disabled **Publish** button with an explanatory
tooltip -- "Publish" was the old, single-step action; it no longer
exists as a control, replaced by the two-step Save-then-Approve flow,
so the button stays visible-but-disabled rather than vanishing, to
orient anyone used to the old UI. A **Canon** record shows a disabled
**Save Changes** (tooltip explains why) and an enabled **Create
Revision**. The Approval Panel (Draft only) collects `Approved By` /
optional `Change Summary` and renders any outstanding diagnostics with
the spec's own framing. A Version History panel (built by reusing
`BibleUsagePanel` with a new optional `title` prop, rather than a
second bespoke component) lists every revision in the chain, tagging
each `CANON -- Default` / `CANON -- Archived` / its raw status.

## Diagnostics: Draft-only Character in Artwork Studio

When the Artwork Generation Panel resolves a Character whose only
`CharacterAppearance` is a Draft, `ResolvedBibleStatus` (both the
backend Pydantic model and its frontend mirror) now carries
`draft_id`/`draft_name` alongside the existing `resolved`/`id`/`name`.
`ArtworkGenerationPanel.tsx`'s `CanonRow` renders that case with the
spec-verbatim message -- "Character Appearance is Draft. Approve the
Appearance Bible before it can govern portrait generation." -- and an
"Open Appearance Bible" button that calls `useStudio()`'s
`selectEntity(draftId)` + `setActiveSection("character-appearance")`,
the same Context-driven navigation `CharacterStudio.tsx` already uses
elsewhere in the app, rather than threading a new callback prop
through `StudioRouter`/`ArtworkStudio` (AC-4's UI half).

## A real bug this release's own verification caught

Building `create_revision()`'s new revision entity by re-slugifying
the unchanged Character name (`slugify(name)`) is wrong the moment a
second revision exists for the same Character: two
`CharacterAppearance` records end up sharing one slug, and
`DuplicateSlugValidator` (part of the default validator pipeline, not
opt-in) flags that as a hard ERROR. This was only caught by running
the real approve -> create-revision -> approve chain against the real
Foundation's `NUM-APPEAR-000003` (Darius Delta) and then running the
full default validator sweep against real data -- the earlier sandbox
testing against `/tmp` copies never exercised two CANON revisions of
the same bible coexisting in a single load. Fixed by suffixing the
slug with the new revision number (`{name}-revision-{n}`), the same
`-take-{n}` disambiguation `numeria_forge.artwork.pipeline` already
uses for repeated `ArtworkTake` slugs.

A second, unrelated bug surfaced the same way: `workflow.py` imported
`REQUIRED_GOVERNED_FIELDS` from
`numeria_forge.domain.canon.validation.character_appearance` (the
validator module), which itself imports from
`numeria_forge.appearance.vocabulary` (the workflow's own package) --
a real circular import that only manifests depending on which module
gets imported first (it happened to never trigger in every sandbox
test this release ran, because those tests always imported
`numeria_forge.appearance` before the validator module; `forge
validate`'s own `build_default_registry()` imports the validator
module directly, and would have hit
`ImportError: cannot import name 'REQUIRED_GOVERNED_FIELDS' from
partially initialized module`). Fixed by moving
`REQUIRED_GOVERNED_FIELDS` into `numeria_forge.appearance.vocabulary`
itself -- the one module both sides already depend on in the same
direction -- so neither the validator nor the workflow module needs to
import from the other.

## Validation

`CharacterAppearanceValidator` (opt-in, `default_enabled=False`, same
as every other brand-new-type validator in this codebase) gained three
checks mirroring `CharacterReferenceSetValidator`'s own `is_active`
triad field-for-field: `canon.character-appearance.invalid-default`
(a non-bool `is_default`, or `is_default: true` on a non-CANON
record), `canon.character-appearance.multiple-defaults` (more than one
CANON+`is_default: true` sibling for one Character -- scoped
per-Character, never Foundation-wide), and
`canon.character-appearance.orphaned-revision` (a
`previous_revision_id` that doesn't resolve to a real
`CharacterAppearance` for the same Character). All three are WARNING
severity, opt-in, and never block a compile on their own -- the hard,
blocking gate lives entirely in `workflow.py`'s `approve_appearance()`
(AC-3).

## Verification

Every check below ran against the real `knowledge/` directory, not a
sandbox copy:

- **AC-10 (backward compatibility):** `find_appearance_for_character("NUM-CHR-000001", ...)`
  (Detective Derivative) resolves to `NUM-APPEAR-000001` -- CANON since
  v1.2.0, still has no `is_default` field, no migration ever run.
- **AC-1/AC-2/AC-8:** approved the real Draft `NUM-APPEAR-000003`
  (Darius Delta) via `approve_appearance()`; it became CANON with
  `is_default: true` and a written `approval` block (`approved_by:
  Dawit`, timestamped, `revision: 1`, change summary). A second
  approve attempt correctly raised `appearance.not-draft`.
- **AC-6/AC-7/AC-8:** `create_revision("NUM-APPEAR-000003")` produced
  `NUM-APPEAR-000004` (DRAFT, `revision: 2`, `previous_revision_id:
  NUM-APPEAR-000003`) without touching the original. Approving it
  flipped `NUM-APPEAR-000003` to `is_default: false` (still `status:
  CANON` -- Archived Canon) and made `NUM-APPEAR-000004` the new
  default; `find_appearance_for_character` immediately reflected the
  change.
- **AC-4:** before approval, `find_appearance_for_character` for
  Darius Delta correctly returned `None` (Draft-only); the Artwork
  Studio's draft-detection fallback correctly located the pending
  Draft for the same Character.
- **AC-3:** a synthetic Draft with a missing governed field and a
  conflicting default correctly produced both
  `appearance.missing-governed-field` and (at the time, v1.8.0 only --
  see the v1.8.1 section below for why this specific diagnostic was
  later removed) `appearance.duplicate-default` diagnostics from
  `validate_for_approval()`, and `approve_appearance()` correctly
  refused with `appearance.approval-validation-failed`.
- **Full validator sweep + real compile:** `build_default_registry()`'s
  entire active pipeline against the real, now-mutated `knowledge/`
  returns **0 ERROR-severity diagnostics**; the opt-in
  `CharacterAppearanceValidator` returns **0 diagnostics**; a full
  `FoundationCompiler().compile()` run against the real repository
  root reports `success: True` with 0 errors.
- **Frontend:** `npx tsc -b --force` across the whole
  `apps/studio/frontend` workspace, zero errors, after every change
  described above including the `ArtworkGenerationPanel.tsx` wiring.

## v1.8.1 -- "Approve & Publish / Replace Default"

Real user feedback on the running Studio (a screenshot of a freshly
authored Character with a Draft Appearance Bible, and only a Save
button plus a disabled, dead-end Publish button visible) surfaced a
gap v1.8.0's own acceptance criteria didn't cover: there was no
visible path from Draft to CANON/Default at all for a first-time
author, and -- worse than a UI gap -- `validate_for_approval()`'s old
unconditional `appearance.duplicate-default` diagnostic made it
*structurally impossible* to ever approve a second, alternate CANON
Appearance Bible for a Character that already had a default. That
directly contradicted this very document's own "a Character may have
multiple Appearance Bibles but exactly one Default" framing -- the
"No, keep as an alternate appearance" outcome the spec calls for
literally could not be reached through this workflow.

**AC-11 -- Automatic Default Assignment.** If a Character has no
existing default CANON Appearance Bible, approving the first one
automatically designates it as the Character's default. No additional
user action required. This already worked correctly as of v1.8.0 (see
the `not existing_canon` branch below) -- v1.8.1 keeps the same rule,
just gives it an override.

**AC-12 -- Replace Default.** If a Character already has a default
CANON Appearance Bible, the user is prompted whether the newly
approved one should become the new default. Exactly one CANON
Appearance Bible per Character may be default at any time, regardless
of which path (automatic or explicit override) set it.

### What changed in `workflow.py`

- **`DefaultConflict(existing_default_id, existing_default_name)`** --
  a new frozen dataclass, deliberately *not* an `ApprovalDiagnostic`.
  An `ApprovalDiagnostic` is inherently blocking; "this Character
  already has a different CANON default" is not a reason to refuse an
  approval, it's a decision the caller needs to make. Conflating the
  two was the root cause of the bug this release fixes.
- **`existing_default_conflict(appearance_id, *, canon) ->
  DefaultConflict | None`** -- read-only. Returns `None` when no
  decision is needed at all: either the Character has no CANON default
  yet (AC-11 applies with no prompt), or the existing default *is*
  this Draft's own `previous_revision_id` (AC-7's "revising the
  default supersedes it automatically" rule already covers that case).
  Otherwise returns the Character's current default, for a caller to
  render AC-12's prompt against.
- **`validate_for_approval()` no longer emits `appearance.
  duplicate-default`.** The check that raised it is gone entirely --
  replaced by the read-only `existing_default_conflict()` above.
  Approving a Draft when the Character already has a different default
  is now always allowed; what happens to `is_default` depends on the
  new `make_default` parameter below, not on whether validation
  passes.
- **`approve_appearance(..., make_default: bool | None = None)`** --
  new parameter. `None` (the v1.8.0 default, fully backward
  compatible) keeps the exact original automatic rule: `true` if this
  revision was already its Character's default before being revised,
  or if the Character has no existing CANON appearance at all (AC-11);
  `false` otherwise. An explicit `True`/`False` is the caller's own
  decision (AC-12) and always wins over the automatic rule. Critically,
  when the *resolved* `make_default` is `True`, every other CANON
  sibling for the Character that currently has `is_default: true` gets
  cleared in the same call -- not just the record's own
  `previous_revision_id` (the only case v1.8.0 handled) -- so an
  explicit override can replace *any* existing default, keeping
  "exactly one default per Character" true even when the caller
  overrides the automatic choice.

### Studio: "Approve & Publish" replaces the disabled Publish button

The disabled, always-visible "Publish" ghost button described in the
v1.8.0 section above is gone -- it never did anything and only
confused first-time authors, per the exact feedback that triggered
this release. In its place, a single Approve button that reads:

- **"Approve & Publish"** when `CharacterAppearanceDetail.
  existing_default` is `null` (no decision needed -- AC-11 applies
  automatically on click: status -> CANON, `is_default: true`,
  available for artwork generation immediately).
- **"Approve"**, alongside a Yes/No prompt -- "Make this the default
  appearance for `{existing_default.name}`? Yes (replaces the current
  default) / No (keep as an alternate appearance)" -- pre-selected to
  "Yes", when `existing_default` is non-null (AC-12). The selected
  choice is sent through as `approveCharacterAppearance()`'s new
  `makeDefault` parameter, which the backend passes straight through
  to `approve_appearance(..., make_default=...)`.

Backend plumbing for this: `CharacterAppearanceDetail` gained an
`existing_default: ExistingDefaultModel | null` field (populated via
`existing_default_conflict()` whenever `status == "DRAFT"`),
`ApproveCharacterAppearanceRequest` gained `make_default: bool | None
= None`, and both the service and router pass it straight through with
no additional logic of their own -- every actual decision still lives
in `numeria_forge.appearance.workflow`, not in the Studio layer.

### Verification (v1.8.1, against real data)

- **AC-11:** created a real Draft `CharacterAppearance` for `NUM-CHR-000003`
  (Function -- a Character with no prior Appearance Bible at all),
  approved it with `make_default=None`; it became CANON with
  `is_default: true`, no prompt involved.
- **AC-12, "No" path:** created a second, alternate Draft for
  `NUM-CHR-000002` (Darius Delta, whose `NUM-APPEAR-000004` was
  already CANON+default), confirmed `existing_default_conflict()`
  correctly identified `NUM-APPEAR-000004` as the conflict, approved
  with `make_default=False`: the new record became CANON but
  non-default, `NUM-APPEAR-000004` was untouched.
- **AC-12, "Yes" path:** created a third Draft for the same Character,
  approved with `make_default=True`: the new record became the new
  CANON default, `NUM-APPEAR-000004` flipped to `is_default: false`
  automatically -- confirming the override clears *any* existing
  default, not only a `previous_revision_id`.
- **Invariant check:** re-loaded the real Canon after all three
  approvals and confirmed exactly one of Darius Delta's four CANON
  Appearance Bibles (`NUM-APPEAR-000003/4/6/7`) has `is_default: true`
  at any point in the sequence.
- **Full validator sweep + real compile:** `build_default_registry()`'s
  22-validator active pipeline against the real, now-mutated
  `knowledge/` returns **0 ERROR-severity diagnostics** (the new
  entities pick up the same pre-existing `orphaned-entity` WARNING
  every `CharacterAppearance` record already carries -- unrelated to
  this change); `FoundationCompiler().compile()` reports `success:
  True`.
- **Frontend:** `npx tsc -b --force` across `apps/studio/frontend`,
  zero errors.

## Files

- `packages/numeria-forge/src/numeria_forge/appearance/workflow.py` (new)
- `packages/numeria-forge/src/numeria_forge/appearance/resolver.py` (two-tier `find_appearance_for_character`)
- `packages/numeria-forge/src/numeria_forge/appearance/vocabulary.py` (`REQUIRED_GOVERNED_FIELDS` now lives here)
- `packages/numeria-forge/src/numeria_forge/appearance/__init__.py` (new exports)
- `packages/numeria-forge/src/numeria_forge/domain/canon/validation/character_appearance.py` (`invalid-default`/`multiple-defaults`/`orphaned-revision` checks)
- `apps/studio/backend/app/models/character_appearance.py`
- `apps/studio/backend/app/services/character_appearance_service.py`
- `apps/studio/backend/app/routers/character_appearance.py`
- `apps/studio/backend/app/models/artwork_authoring.py` (`draft_id`/`draft_name` on `ResolvedBibleStatus`)
- `apps/studio/backend/app/services/artwork_authoring_service.py` (`_appearance_status()` draft-detection fallback)
- `apps/studio/frontend/src/api/characterAppearance.ts`
- `apps/studio/frontend/src/api/artwork-authoring.ts`
- `apps/studio/frontend/src/components/bible/BibleUsagePanel.tsx` (optional `title` prop)
- `apps/studio/frontend/src/studios/CharacterAppearanceStudio/CharacterAppearanceStudio.tsx`
- `apps/studio/frontend/src/components/authoring/ArtworkGenerationPanel/ArtworkGenerationPanel.tsx` ("Open Appearance Bible" diagnostic)
- `knowledge/character-appearances/NUM-APPEAR-000003-darius-delta/` (real proof-of-concept: approved Draft, now Archived Canon)
- `knowledge/character-appearances/NUM-APPEAR-000004-darius-delta-revision-2/` (real proof-of-concept: revision 2, current default)
- `knowledge/character-appearances/NUM-APPEAR-000005-function-appearance/` (v1.8.1 real proof-of-concept: AC-11, Function's first-ever CANON appearance, auto-defaulted)
- `knowledge/character-appearances/NUM-APPEAR-000006-darius-delta-winter-stakeout-look/` (v1.8.1 real proof-of-concept: AC-12 "No" path, CANON alternate, not default)
- `knowledge/character-appearances/NUM-APPEAR-000007-darius-delta-summer-rooftop-chase-look/` (v1.8.1 real proof-of-concept: AC-12 "Yes" path, new CANON default)
