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

from numeria_forge.domain.canon.entity import CanonEntity as ForgeCanonEntity

from app.core import repository_root
from app.models.workspace_studio import (
    MemberRef,
    ProjectDetail,
    ProjectRef,
    ProjectSummary,
    RecentActivityItem,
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
            books=[
                _ref(entity) for entity in visible if entity.type == "Book"
            ],
            stories=[
                _ref(entity) for entity in visible if entity.type == "Scene"
            ],
            reels=[
                _ref(entity) for entity in visible if entity.type == "Reel"
            ],
            last_build=_last_build(),
            referenced_entity_count=len(composition.referenced),
            dependency_entity_count=len(composition.dependencies),
            referenced=[_ref(entity) for entity in composition.referenced],
        )


workspace_studio_service = WorkspaceStudioService()
