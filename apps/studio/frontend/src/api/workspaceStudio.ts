/** Client for `/api/workspaces` and `/api/projects` (v0.79.0 --
 * "Workspace & Project Studio"). Mirrors `api/bookStudio.ts`'s
 * fetch-wrapper convention.
 *
 * Every read here goes to the backend rather than being derived from
 * `entities` (the full Canon graph `useStudio()` already loads) --
 * unlike Book Studio's page-resolution data, Workspace/Project
 * summary counts need `KnowledgeQuery.in_project()`'s real
 * global-vs-local resolution logic, which only exists in
 * `numeria_forge` (Python), not duplicated here in TypeScript. */

const API_BASE_URL = "http://127.0.0.1:8001";

async function request<TResponse>(
  path: string,
  init?: RequestInit,
): Promise<TResponse> {
  const response = await fetch(`${API_BASE_URL}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });

  const payload = (await response.json()) as
    | TResponse
    | { detail?: string };

  if (!response.ok) {
    throw new Error(
      payload && typeof payload === "object" && "detail" in payload && payload.detail
        ? String(payload.detail)
        : `Request failed: ${response.status} ${response.statusText}`,
    );
  }

  return payload as TResponse;
}

export interface ProjectRef {
  id: string;
  // v0.80.0 -- optional/empty for older callers (e.g. a Workspace's
  // homogeneous `projects` list); always populated for the
  // heterogeneously-typed `referenced` list.
  type?: string;
  name: string;
  slug?: string;
}

export interface MemberRef {
  // v0.81.0 -- "Permission Foundation". Read-only display of a
  // WorkspaceMembership -- no member-management UI yet (`forge
  // workspace member add/remove/role` is still the only way to
  // change one).
  user_id: string;
  display_name: string;
  email: string;
  role: string;
  membership_status: string;
}

export interface RecentActivityItem {
  id: string;
  type: string;
  name: string;
  path: string;
  modified_at: string;
}

export interface WorkspaceSummary {
  id: string;
  name: string;
  slug: string;
  owner_id: string;
  description: string | null;
  project_count: number;
}

export interface WorkspaceDetail extends WorkspaceSummary {
  projects: ProjectRef[];
  entity_count: number;
  entity_counts_by_type: Record<string, number>;
  recent_activity: RecentActivityItem[];
  last_build: Record<string, unknown> | null;
  // v0.81.0 -- "Permission Foundation".
  owners: MemberRef[];
  members: MemberRef[];
}

export interface ProjectSummary {
  id: string;
  name: string;
  slug: string;
  workspace_id: string;
  workspace_name: string;
  description: string | null;
}

export interface ProjectDetail extends ProjectSummary {
  total_entity_count: number;
  global_entity_count: number;
  local_entity_count: number;
  entity_counts_by_type: Record<string, number>;
  books: ProjectRef[];
  stories: ProjectRef[];
  reels: ProjectRef[];
  last_build: Record<string, unknown> | null;

  // v0.80.0 -- "Project References". The stricter "referenced Canon"
  // view alongside the broader visible-Canon fields above -- see
  // ProjectOverview.tsx's "Referenced Canon" card.
  referenced_entity_count: number;
  dependency_entity_count: number;
  referenced: ProjectRef[];
}

export function listWorkspaces(): Promise<WorkspaceSummary[]> {
  return request<WorkspaceSummary[]>("/api/workspaces");
}

export function getWorkspace(
  workspaceId: string,
): Promise<WorkspaceDetail> {
  return request<WorkspaceDetail>(
    `/api/workspaces/${workspaceId}`,
  );
}

export function listProjectsInWorkspace(
  workspaceId: string,
): Promise<ProjectSummary[]> {
  return request<ProjectSummary[]>(
    `/api/workspaces/${workspaceId}/projects`,
  );
}

export function getProject(
  projectId: string,
): Promise<ProjectSummary> {
  return request<ProjectSummary>(
    `/api/projects/${projectId}`,
  );
}

export function getProjectSummary(
  projectId: string,
): Promise<ProjectDetail> {
  return request<ProjectDetail>(
    `/api/projects/${projectId}/summary`,
  );
}
