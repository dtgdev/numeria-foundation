"""Pydantic response models for `/api/workspaces/*` and
`/api/projects/*` (v0.79.0 -- "Workspace & Project Studio"; `BookCard`/
`StoryCard`/`entity_ids_by_type`/`referenced_ids_by_type` added in
v0.93.0 -- "Workspace Studio Polish").

Deliberately thin: identity fields mirror the real Canon `Workspace`/
`Project` entities from `numeria_forge` (v0.78.0 -- "Workspace
Foundation") almost verbatim, and the summary counts are computed
straight from `KnowledgeQuery.in_project()` at request time (see
`workspace_studio_service.py`) -- there is no separate database-backed
workspace model, matching the domain layer's own "resolves directly
from the Canon" design.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class ProjectRef(BaseModel):
    """A lightweight pointer to an entity -- enough for a list item
    without pulling in that entity's full summary counts. Despite the
    name (kept from v0.79.0, where it only ever pointed at Projects),
    also used for any other entity reference list (Books, Stories,
    Reels, and -- v0.80.0 -- a Project's `PROJECT_REFERENCES` targets,
    which unlike the others are heterogeneously typed, hence `type`
    being a real field here rather than implied by context)."""

    id: str
    type: str = ""
    name: str
    slug: str = ""


class BookCard(BaseModel):
    """v0.93.0 -- "Workspace Studio Polish". A richer replacement for
    `ProjectRef` on `ProjectDetail.books`: real per-Book production
    signal (scene count, how many of those scenes already have
    published artwork/approved narration, whether the Book's Reel has
    an authored AnimationDirection) computed the same way Production
    Studio's own readiness rollup does -- by actually resolving the
    Book (`numeria_forge.books.resolve_book()`), not by guessing from
    field presence. `resolvable=False` (composition errors -- a
    missing page, an unresolvable Scene, etc.) degrades gracefully to
    the counts staying at 0 rather than the whole card disappearing;
    the Book itself is still real Canon and still worth showing."""

    id: str
    type: str = "Book"
    name: str
    slug: str = ""
    resolvable: bool = True
    scene_count: int = 0
    artwork_ready_count: int = 0
    narration_ready_count: int = 0
    #: Whether this Book's Reel (if any -- `HAS_REEL`) has at least
    #: one authored `AnimationDirection` (`HAS_ANIMATION_DIRECTION`).
    #: Animation is authored per-Reel (a whole-Book timeline), not
    #: per-Scene -- see `StoryCard.animation_ready`'s docstring for
    #: why that same flag is repeated per-Scene below.
    animation_ready: bool = False
    reel_id: str | None = None


class StoryCard(BaseModel):
    """v0.93.0 -- "Workspace Studio Polish". A richer replacement for
    `ProjectRef` on `ProjectDetail.stories`: which Book/page this
    Scene belongs to, and the same three readiness signals a producer
    checks in Production Studio -- artwork, voice (narration), and
    animation -- each True/False rather than requiring a separate
    click-through to find out. `animation_ready` is inherited from the
    owning Book's Reel (see `BookCard.animation_ready`): Animation
    Direction is authored once per Reel/Book, not per Scene, so every
    Scene card in the same Book legitimately shows the same value --
    this is an honest architectural fact, not an approximation."""

    id: str
    type: str = "Scene"
    name: str
    slug: str = ""
    book_id: str | None = None
    book_name: str | None = None
    scene_number: int | None = None
    artwork_ready: bool = False
    voice_ready: bool = False
    animation_ready: bool = False


class MemberRef(BaseModel):
    """One `WorkspaceMembership`, resolved to its User's display
    identity (v0.81.0 -- "Permission Foundation"). Read-only here --
    Studio has no member-management UI yet (`forge workspace member
    add/remove/role` is still the only way to change one); see
    docs/architecture/PERMISSIONS.md's "Studio scope" section."""

    user_id: str
    display_name: str
    email: str
    role: str
    membership_status: str


class RecentActivityItem(BaseModel):
    """One recently-modified Canon entity, ordered by real filesystem
    mtime on its `entity.yaml` -- not a fabricated "activity feed":
    this Canon has no authored timestamp field (no `created_at`/
    `updated_at` on any entity type as of v0.79.0), so the only
    honest signal available for "recent" is when the file itself was
    last written."""

    id: str
    type: str
    name: str
    path: str
    modified_at: str


class WorkspaceSummary(BaseModel):
    id: str
    name: str
    slug: str
    owner_id: str
    description: str | None = None
    project_count: int = 0


class WorkspaceDetail(WorkspaceSummary):
    projects: list[ProjectRef] = Field(default_factory=list)
    #: v0.81.0 -- "Permission Foundation". The active Owner(s) and
    #: full active membership list, resolved through
    #: `WorkspaceMembership` entities -- distinct from `owner_id`
    #: above, which stays the v0.78.0 plain-text field for backward
    #: compatibility (see PERMISSIONS.md's "status field conflict"
    #: note for why `WorkspaceMembership` needed its own
    #: `membership_status` rather than reusing this Canon's `status`).
    #: Empty for a Workspace that hasn't opted into the permission
    #: system yet (no memberships declared) -- not an error, matching
    #: this release's "nothing breaks until you declare a member"
    #: stance.
    owners: list[MemberRef] = Field(default_factory=list)
    members: list[MemberRef] = Field(default_factory=list)
    #: Distinct entities visible across every Project in this
    #: Workspace (global Canon + anything scoped to one of its
    #: Projects) -- a set union, not a sum, so a global entity
    #: visible to multiple Projects is only counted once.
    entity_count: int = 0
    entity_counts_by_type: dict[str, int] = Field(default_factory=dict)
    recent_activity: list[RecentActivityItem] = Field(default_factory=list)
    #: The Foundation's last compile *in this backend session* (same
    #: "has_compiled: false"-style honesty `CompilerService.get_report()`
    #: already uses elsewhere) -- compiling is not yet scoped per
    #: Workspace/Project (v0.78.0/v0.79.0 both explicitly defer that),
    #: so this is the one, foundation-wide build, not a Workspace-
    #: specific one.
    last_build: dict | None = None


class ProjectSummary(BaseModel):
    id: str
    name: str
    slug: str
    workspace_id: str
    workspace_name: str
    description: str | None = None


class ProjectDetail(ProjectSummary):
    #: Every entity `KnowledgeQuery.in_project()` returns: global
    #: Canon (visible to every Project) plus anything explicitly
    #: scoped to this one. Split into global/local so the UI can show
    #: "this Project's own content" separately from "the shared Canon
    #: it can see" -- this is the "visible Canon" view (v0.79.0).
    #: `referenced`/`referenced_entity_count`/`dependency_entity_count`
    #: below are the newer, stricter "referenced Canon" view (v0.80.0
    #: -- "Project References"): what this Project *intentionally*
    #: uses, not just what it *can see*. Both views are kept side by
    #: side rather than one replacing the other -- see
    #: `docs/architecture/PROJECT_REFERENCES.md`.
    total_entity_count: int = 0
    global_entity_count: int = 0
    local_entity_count: int = 0
    entity_counts_by_type: dict[str, int] = Field(default_factory=dict)
    #: v0.93.0 -- "Workspace Studio Polish". Every visible entity's id,
    #: grouped by type -- what the Canon Summary card's chips resolve
    #: to when clicked ("Artwork (24)" -> the 24 real ids behind it),
    #: so Studio can open the right type-specific view pre-filtered to
    #: exactly this Project rather than the whole Canon. Same grouping
    #: `entity_counts_by_type` above already counts, just with the ids
    #: kept instead of thrown away.
    entity_ids_by_type: dict[str, list[str]] = Field(default_factory=dict)
    books: list[BookCard] = Field(default_factory=list)
    stories: list[StoryCard] = Field(default_factory=list)
    reels: list[ProjectRef] = Field(default_factory=list)
    #: See `WorkspaceDetail.last_build`'s docstring -- same caveat,
    #: same field shape, not Project-scoped.
    last_build: dict | None = None

    #: v0.80.0 -- "Project References". `referenced` is this
    #: Project's direct `PROJECT_REFERENCES` targets (from
    #: `KnowledgeQuery.for_project().referenced`) -- the explicit,
    #: intentional set, not everything visible.
    #: `dependency_entity_count` is how many additional entities those
    #: references structurally require (`for_project().dependencies`,
    #: e.g. a referenced Book's own BookPages) -- resolved
    #: automatically, not separately declared, so it's reported as a
    #: count rather than a full list.
    referenced_entity_count: int = 0
    dependency_entity_count: int = 0
    referenced: list[ProjectRef] = Field(default_factory=list)
    #: v0.93.0 -- same idea as `entity_ids_by_type` above, but grouping
    #: `referenced` (the stricter, intentional set) instead of the
    #: broad `visible` set -- powers clickable chips on the
    #: "Referenced Canon" card specifically.
    referenced_ids_by_type: dict[str, list[str]] = Field(default_factory=dict)
