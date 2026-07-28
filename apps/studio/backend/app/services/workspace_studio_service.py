"""Backend for `/api/workspaces/*` and `/api/projects/*` (v0.79.0 --
"Workspace & Project Studio").

Goes straight through `numeria_forge`'s real `KnowledgeQuery`
(reusing `compiler_service.get_knowledge_model()`, the same cached
model `build_explorer_service.py` already shares -- see that
service's own docstring for why this is preferred over a second,
independent Canon load) rather than introducing any database-backed
workspace model of its own: `KnowledgeQuery.workspaces()` /
`.projects()` / `.projects_in_workspace()` / `.in_project()` are the
v0.78.0 ("Workspace Foundation") resolution primitives this service
is a thin read-only wrapper over.

No writes here yet -- creating a Workspace/Project from Studio still
means `forge workspace create` / `forge project create` on the
command line (v0.78.0). Studio-side creation is a natural follow-on,
not part of this release's scope (which is "make the domain layer
*visible*", per the brief).
"""

from __future__ import annotations

import datetime
from pathlib import Path

from numeria_forge.books import BookCompositionError
from numeria_forge.books.resolver import ResolvedBook, resolve_book
from numeria_forge.domain.canon.entity import CanonEntity as ForgeCanonEntity

from app.core import repository_root
from app.models.workspace_studio import (
    BookCard,
    MemberRef,
    ProjectDetail,
    ProjectRef,
    ProjectSummary,
    RecentActivityItem,
    StoryCard,
    WorkspaceDetail,
    WorkspaceSummary,
)
from app.services.compiler_service import compiler_service


class WorkspaceNotFoundError(Exception):
    pass


class ProjectNotFoundError(Exception):
    pass


def _display_name(entity: ForgeCanonEntity) -> str:
    return str(entity.get("name") or entity.get("title") or entity.id)


def _members(canon, workspace_id: str) -> list[MemberRef]:
    """Every `WorkspaceMembership` declared for `workspace_id`,
    resolved to its User's display identity (v0.81.0 -- "Permission
    Foundation"). Includes revoked memberships too (Studio shows the
    full roster, not just active ones) -- filter by
    `membership_status` client-side if only active members are
    wanted, same convention `forge workspace member list` uses."""

    refs = []

    for membership in sorted(
        (
            m
            for m in canon.by_type("WorkspaceMembership")
            if m.get("workspace") == workspace_id
        ),
        key=lambda entity: entity.id,
    ):
        user = canon.entities.get(membership.get("user"))
        refs.append(
            MemberRef(
                user_id=str(membership.get("user") or ""),
                display_name=str(user.get("display_name") or user.id) if user else "",
                email=str(user.get("email") or "") if user else "",
                role=str(membership.get("role") or ""),
                membership_status=str(membership.get("membership_status") or ""),
            )
        )

    return refs


def _ref(entity: ForgeCanonEntity) -> ProjectRef:
    return ProjectRef(
        id=entity.id,
        type=entity.type,
        name=_display_name(entity),
        slug=str(entity.get("slug") or entity.id),
    )


def _counts_by_type(entities: list[ForgeCanonEntity]) -> dict[str, int]:
    counts: dict[str, int] = {}

    for entity in entities:
        counts[entity.type] = counts.get(entity.type, 0) + 1

    return dict(sorted(counts.items()))


def _workspace_id_of(project: ForgeCanonEntity) -> str | None:
    workspace = project.get("workspace")

    if isinstance(workspace, dict):
        workspace_id = workspace.get("id")
        return str(workspace_id) if workspace_id else None

    return None


def _project_scope_id(entity: ForgeCanonEntity) -> str | None:
    project = entity.get("project")

    if isinstance(project, dict):
        project_id = project.get("id")
        return str(project_id) if project_id else None

    return None


def _ids_by_type(entities: list[ForgeCanonEntity]) -> dict[str, list[str]]:
    """v0.93.0 -- "Workspace Studio Polish". Same grouping
    `_counts_by_type()` does, but keeping the ids instead of throwing
    them away -- what a clicked Canon Summary chip resolves to."""

    grouped: dict[str, list[str]] = {}

    for entity in entities:
        grouped.setdefault(entity.type, []).append(entity.id)

    for ids in grouped.values():
        ids.sort()

    return dict(sorted(grouped.items()))


def _book_reel_animation_ready(query, book_id: str) -> tuple[str | None, bool]:
    """v0.93.0. A Book's own Reel (`HAS_REEL`, at most one per the
    v0.75.0 "no orphan reels" rule `reel/resolver.py` enforces) and
    whether that Reel has at least one authored `AnimationDirection`
    (`HAS_ANIMATION_DIRECTION`) -- the same edges Animation Studio's
    own `resolve_animation()` walks, read directly rather than through
    that resolver since only existence is needed here, not a full
    manifest resolution."""

    reels = query.related(book_id, "HAS_REEL")
    if not reels:
        return None, False

    reel = reels[0]
    directions = query.related(reel.id, "HAS_ANIMATION_DIRECTION")
    return reel.id, len(directions) > 0


def _resolve_book_cache(
    query, book_ids: list[str]
) -> dict[str, ResolvedBook | None]:
    """v0.93.0. `resolve_book()` walks every page of a Book -- calling
    it once per Book (not once per Scene) and sharing the result
    across every Scene's `StoryCard` avoids re-walking the same Book
    once per page. `None` means the Book failed to resolve
    (`BookCompositionError`) -- callers degrade gracefully rather than
    raising, matching `BookCard.resolvable`'s own docstring."""

    cache: dict[str, ResolvedBook | None] = {}

    for book_id in book_ids:
        try:
            cache[book_id] = resolve_book(book_id, query)
        except BookCompositionError:
            cache[book_id] = None

    return cache


def _last_build() -> dict | None:
    """The Foundation's last compile in this backend session, if any
    -- see `WorkspaceDetail.last_build`'s docstring for why this is
    not (yet) scoped per Workspace/Project."""

    return compiler_service.get_report()


class WorkspaceStudioService:
    def _query(self):
        return compiler_service.get_knowledge_model().query

    # -- Workspaces --------------------------------------------------

    def list_workspaces(self) -> list[WorkspaceSummary]:
        query = self._query()

        return [
            WorkspaceSummary(
                id=workspace.id,
                name=_display_name(workspace),
                slug=str(workspace.get("slug") or workspace.id),
                owner_id=str(workspace.get("owner_id") or ""),
                description=workspace.get("description"),
                project_count=len(
                    query.projects_in_workspace(workspace.id)
                ),
            )
            for workspace in sorted(
                query.workspaces(), key=lambda e: e.id
            )
        ]

    def get_workspace(self, workspace_id: str) -> WorkspaceDetail:
        query = self._query()
        workspace = query.get(workspace_id)

        if workspace is None or workspace.type != "Workspace":
            raise WorkspaceNotFoundError(workspace_id)

        projects = query.projects_in_workspace(workspace_id)

        # Union (not sum) across every Project's in_project() result,
        # so a global entity visible to several Projects in this
        # Workspace is only counted once -- see WorkspaceDetail.
        # entity_count's docstring.
        visible: dict[str, ForgeCanonEntity] = {}

        for project in projects:
            for entity in query.in_project(project.id):
                visible[entity.id] = entity

        visible_entities = list(visible.values())
        root = repository_root()

        recent = sorted(
            visible_entities,
            key=lambda e: e.source_path.stat().st_mtime,
            reverse=True,
        )[:10]

        members = _members(query.canon, workspace.id)
        owners = [member for member in members if member.role == "owner" and member.membership_status == "active"]

        return WorkspaceDetail(
            id=workspace.id,
            name=_display_name(workspace),
            slug=str(workspace.get("slug") or workspace.id),
            owner_id=str(workspace.get("owner_id") or ""),
            description=workspace.get("description"),
            project_count=len(projects),
            projects=[_ref(project) for project in projects],
            owners=owners,
            members=members,
            entity_count=len(visible_entities),
            entity_counts_by_type=_counts_by_type(visible_entities),
            recent_activity=[
                RecentActivityItem(
                    id=entity.id,
                    type=entity.type,
                    name=_display_name(entity),
                    path=str(entity.source_path.relative_to(root)),
                    modified_at=datetime.datetime.fromtimestamp(
                        entity.source_path.stat().st_mtime,
                        tz=datetime.timezone.utc,
                    ).isoformat(),
                )
                for entity in recent
            ],
            last_build=_last_build(),
        )

    def list_projects_in_workspace(
        self, workspace_id: str
    ) -> list[ProjectSummary]:
        query = self._query()
        workspace = query.get(workspace_id)

        if workspace is None or workspace.type != "Workspace":
            raise WorkspaceNotFoundError(workspace_id)

        workspace_name = _display_name(workspace)

        return [
            ProjectSummary(
                id=project.id,
                name=_display_name(project),
                slug=str(project.get("slug") or project.id),
                workspace_id=workspace_id,
                workspace_name=workspace_name,
                description=project.get("description"),
            )
            for project in query.projects_in_workspace(workspace_id)
        ]

    # -- Projects ------------------------------------------------------

    def get_project(self, project_id: str) -> ProjectSummary:
        query = self._query()
        project = query.get(project_id)

        if project is None or project.type != "Project":
            raise ProjectNotFoundError(project_id)

        workspace_id = _workspace_id_of(project)
        workspace = query.get(workspace_id) if workspace_id else None

        return ProjectSummary(
            id=project.id,
            name=_display_name(project),
            slug=str(project.get("slug") or project.id),
            workspace_id=workspace_id or "",
            workspace_name=(
                _display_name(workspace) if workspace is not None else ""
            ),
            description=project.get("description"),
        )

    def _book_cards(self, query, books: list[ForgeCanonEntity]) -> list[BookCard]:
        """v0.93.0 -- "Workspace Studio Polish". One `BookCard` per
        visible Book, `resolve_book()`'d for real scene/artwork/
        narration counts (see `_resolve_book_cache()`'s docstring for
        why resolution is shared rather than repeated per-Scene)."""

        resolved = _resolve_book_cache(query, [book.id for book in books])
        cards: list[BookCard] = []

        for book in books:
            reel_id, animation_ready = _book_reel_animation_ready(query, book.id)
            result = resolved.get(book.id)

            if result is None:
                cards.append(
                    BookCard(
                        id=book.id,
                        name=_display_name(book),
                        slug=str(book.get("slug") or book.id),
                        resolvable=False,
                        reel_id=reel_id,
                        animation_ready=animation_ready,
                    )
                )
                continue

            cards.append(
                BookCard(
                    id=book.id,
                    name=_display_name(book),
                    slug=str(book.get("slug") or book.id),
                    resolvable=True,
                    scene_count=len(result.pages),
                    artwork_ready_count=sum(
                        1 for page in result.pages if page.artwork_take is not None
                    ),
                    narration_ready_count=sum(
                        1 for page in result.pages if page.narration is not None
                    ),
                    animation_ready=animation_ready,
                    reel_id=reel_id,
                )
            )

        return cards

    def _story_cards(
        self, query, scenes: list[ForgeCanonEntity], books: list[ForgeCanonEntity]
    ) -> list[StoryCard]:
        """v0.93.0. One `StoryCard` per visible Scene -- owning Book
        found by walking `COMPOSES_SCENE` (incoming) to the BookPage,
        then `HAS_BOOK_PAGE` (incoming) to the Book, reusing the same
        `resolve_book()` cache `_book_cards()` already built so a
        Book shared by many Scenes is only resolved once total across
        both card types."""

        resolved = _resolve_book_cache(query, [book.id for book in books])
        book_names = {book.id: _display_name(book) for book in books}
        book_animation = {
            book.id: _book_reel_animation_ready(query, book.id)[1]
            for book in books
        }

        cards: list[StoryCard] = []

        for scene in scenes:
            pages = query.related(scene.id, "COMPOSES_SCENE", direction="incoming")
            page = pages[0] if pages else None

            book_id: str | None = None
            if page is not None:
                owners = query.related(page.id, "HAS_BOOK_PAGE", direction="incoming")
                book_id = owners[0].id if owners else None

            resolved_book = resolved.get(book_id) if book_id else None
            resolved_page = None

            if resolved_book is not None and page is not None:
                resolved_page = next(
                    (
                        candidate
                        for candidate in resolved_book.pages
                        if candidate.book_page.id == page.id
                    ),
                    None,
                )

            cards.append(
                StoryCard(
                    id=scene.id,
                    name=_display_name(scene),
                    slug=str(scene.get("slug") or scene.id),
                    book_id=book_id,
                    book_name=book_names.get(book_id) if book_id else None,
                    scene_number=(
                        resolved_page.page_number if resolved_page else None
                    ),
                    artwork_ready=(
                        resolved_page is not None
                        and resolved_page.artwork_take is not None
                    ),
                    voice_ready=(
                        resolved_page is not None
                        and resolved_page.narration is not None
                    ),
                    animation_ready=book_animation.get(book_id, False)
                    if book_id
                    else False,
                )
            )

        return cards

    def get_project_summary(self, project_id: str) -> ProjectDetail:
        query = self._query()
        project = query.get(project_id)

        if project is None or project.type != "Project":
            raise ProjectNotFoundError(project_id)

        workspace_id = _workspace_id_of(project)
        workspace = query.get(workspace_id) if workspace_id else None

        visible = list(query.in_project(project_id))
        local = [
            entity
            for entity in visible
            if _project_scope_id(entity) == project_id
        ]
        local_ids = {entity.id for entity in local}
        global_ = [
            entity for entity in visible if entity.id not in local_ids
        ]

        visible_books = [entity for entity in visible if entity.type == "Book"]
        visible_scenes = [entity for entity in visible if entity.type == "Scene"]

        # v0.80.0 -- "Project References": the stricter "referenced
        # Canon" view, resolved through the real `PROJECT_REFERENCES`
        # graph edges rather than the broad visibility rule above.
        composition = query.for_project(project_id)

        return ProjectDetail(
            id=project.id,
            name=_display_name(project),
            slug=str(project.get("slug") or project.id),
            workspace_id=workspace_id or "",
            workspace_name=(
                _display_name(workspace) if workspace is not None else ""
            ),
            description=project.get("description"),
            total_entity_count=len(visible),
            global_entity_count=len(global_),
            local_entity_count=len(local),
            entity_counts_by_type=_counts_by_type(visible),
            entity_ids_by_type=_ids_by_type(visible),
            books=self._book_cards(query, visible_books),
            stories=self._story_cards(query, visible_scenes, visible_books),
            reels=[
                _ref(entity) for entity in visible if entity.type == "Reel"
            ],
            last_build=_last_build(),
            referenced_entity_count=len(composition.referenced),
            dependency_entity_count=len(composition.dependencies),
            referenced=[_ref(entity) for entity in composition.referenced],
            referenced_ids_by_type=_ids_by_type(list(composition.referenced)),
        )


workspace_studio_service = WorkspaceStudioService()
