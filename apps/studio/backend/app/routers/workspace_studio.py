"""`/api/workspaces` and `/api/projects` (v0.79.0 -- "Workspace &
Project Studio").

    GET /api/workspaces
    GET /api/workspaces/{workspace_id}
    GET /api/workspaces/{workspace_id}/projects
    GET /api/projects/{project_id}
    GET /api/projects/{project_id}/summary

All five resolve directly from the real Canon (via
`workspace_studio_service`'s `KnowledgeQuery` wrapper) -- no writes,
no database-backed workspace model. Kept intentionally narrow, per
the v0.79.0 brief: Studio-side creation of new Workspaces/Projects
still goes through `forge workspace create`/`forge project create`.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from app.models.workspace_studio import (
    ProjectDetail,
    ProjectSummary,
    WorkspaceDetail,
    WorkspaceSummary,
)
from app.services.workspace_studio_service import (
    ProjectNotFoundError,
    WorkspaceNotFoundError,
    workspace_studio_service,
)

router = APIRouter(tags=["workspace-studio"])


@router.get("/api/workspaces", response_model=list[WorkspaceSummary])
def list_workspaces() -> list[WorkspaceSummary]:
    return workspace_studio_service.list_workspaces()


@router.get(
    "/api/workspaces/{workspace_id}", response_model=WorkspaceDetail
)
def get_workspace(workspace_id: str) -> WorkspaceDetail:
    try:
        return workspace_studio_service.get_workspace(workspace_id)
    except WorkspaceNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No Workspace found with id '{error}'",
        ) from error


@router.get(
    "/api/workspaces/{workspace_id}/projects",
    response_model=list[ProjectSummary],
)
def list_projects_in_workspace(
    workspace_id: str,
) -> list[ProjectSummary]:
    try:
        return workspace_studio_service.list_projects_in_workspace(
            workspace_id
        )
    except WorkspaceNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No Workspace found with id '{error}'",
        ) from error


@router.get("/api/projects/{project_id}", response_model=ProjectSummary)
def get_project(project_id: str) -> ProjectSummary:
    try:
        return workspace_studio_service.get_project(project_id)
    except ProjectNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No Project found with id '{error}'",
        ) from error


@router.get(
    "/api/projects/{project_id}/summary", response_model=ProjectDetail
)
def get_project_summary(project_id: str) -> ProjectDetail:
    try:
        return workspace_studio_service.get_project_summary(project_id)
    except ProjectNotFoundError as error:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No Project found with id '{error}'",
        ) from error
