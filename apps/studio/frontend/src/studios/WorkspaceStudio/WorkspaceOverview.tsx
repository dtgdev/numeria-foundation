import { useEffect, useState } from "react";

import { Badge, Button, Card, StatusMessage } from "../../components/ui";

import type { NumeriaEntity } from "../../engine";

import {
  getWorkspace,
  type WorkspaceDetail,
} from "../../api/workspaceStudio";

import LastBuildCard from "./LastBuildCard";

interface WorkspaceOverviewProps {
  workspaceId: string;
  onSelectProject: (projectId: string) => void;
  onOpenEntity?: (entity: NumeriaEntity) => void;
}

/** The highlighted entity types the brief calls out by name ("Canon
 * entity counts ... Books, Reels") -- shown as their own call-out
 * badges above the full `entity_counts_by_type` breakdown, which
 * still lists every type present. */
const HIGHLIGHTED_TYPES = [
  "Character",
  "Scene",
  "Book",
  "Reel",
];

function formatTimestamp(iso: string): string {
  const parsed = new Date(iso);
  return Number.isNaN(parsed.getTime()) ? iso : parsed.toLocaleString();
}

/**
 * v0.79.0 -- "Workspace & Project Studio". The Workspace-level view:
 * details, its Projects (each a doorway into `ProjectOverview`),
 * recent Canon activity, entity counts by type, and the Foundation's
 * last build -- resolved through the real backend
 * `/api/workspaces/{id}` endpoint (`workspace_studio_service.py`,
 * itself a thin wrapper over `KnowledgeQuery`), not derived
 * client-side -- see `api/workspaceStudio.ts`'s docstring for why.
 */
export default function WorkspaceOverview({
  workspaceId,
  onSelectProject,
  onOpenEntity,
}: WorkspaceOverviewProps) {
  const [workspace, setWorkspace] = useState<WorkspaceDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showBreakdown, setShowBreakdown] = useState(false);

  useEffect(() => {
    let cancelled = false;

    setLoading(true);
    setError(null);
    setShowBreakdown(false);

    getWorkspace(workspaceId)
      .then((detail) => {
        if (!cancelled) setWorkspace(detail);
      })
      .catch((err) => {
        if (!cancelled) {
          setError(
            err instanceof Error
              ? err.message
              : "Failed to load the Workspace.",
          );
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [workspaceId]);

  if (loading) {
    return <p>Loading Workspace…</p>;
  }

  if (error || !workspace) {
    return (
      <StatusMessage tone="danger">
        {error ?? "Workspace not found."}
      </StatusMessage>
    );
  }

  return (
    <div className="workspace-studio">
      <Card
        title={workspace.name}
        description={workspace.description ?? undefined}
        padding="small"
        className="workspace-studio-header"
      >
        <div className="workspace-studio-meta">
          <span>
            <strong>Slug</strong> {workspace.slug}
          </span>
          <span>
            <strong>ID</strong> {workspace.id}
          </span>
          <span>
            <strong>Owner</strong> {workspace.owner_id}
          </span>
          <span>
            <strong>Projects</strong> {workspace.project_count}
          </span>
        </div>
      </Card>

      <Card
        title="Members"
        description={
          workspace.members.length === 0
            ? "This Workspace hasn't declared any members yet"
            : `${workspace.owners.length} active Owner(s), ${workspace.members.length} total`
        }
        padding="small"
      >
        {workspace.members.length === 0 ? (
          <StatusMessage tone="info">
            No members declared yet -- run{" "}
            <code>forge workspace member add</code> to declare the first
            one (it must be --role owner).
          </StatusMessage>
        ) : (
          <ul className="workspace-studio-list">
            {workspace.members.map((member) => (
              <li key={member.user_id}>
                <div>
                  <strong>{member.display_name || member.email || member.user_id}</strong>
                  <small>{member.email}</small>
                </div>

                <div className="workspace-studio-highlight-row">
                  <Badge tone="brand">
                    {member.role.charAt(0).toUpperCase() + member.role.slice(1)}
                  </Badge>
                  <Badge
                    tone={member.membership_status === "active" ? "success" : "warning"}
                  >
                    {member.membership_status.charAt(0).toUpperCase() +
                      member.membership_status.slice(1)}
                  </Badge>
                </div>
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Card title="Projects" padding="small">
        {workspace.projects.length === 0 ? (
          <StatusMessage tone="info">
            No Projects in this Workspace yet -- run{" "}
            <code>forge project create</code>.
          </StatusMessage>
        ) : (
          <ul className="workspace-studio-list">
            {workspace.projects.map((project) => (
              <li key={project.id}>
                <div>
                  <strong>{project.name}</strong>
                  <small>{project.id}</small>
                </div>

                <Button
                  variant="secondary"
                  onClick={() => onSelectProject(project.id)}
                >
                  Open Project Studio →
                </Button>
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Card
        title="Canon Entity Counts"
        description={`${workspace.entity_count} total entities visible to this Workspace's Projects`}
        padding="small"
        action={
          <Button
            variant="ghost"
            onClick={() => setShowBreakdown((value) => !value)}
          >
            {showBreakdown ? "Hide breakdown" : "View breakdown"}
          </Button>
        }
      >
        <div className="workspace-studio-highlight-row">
          {HIGHLIGHTED_TYPES.map((type) => (
            <Badge key={type} tone="brand">
              {type}: {workspace.entity_counts_by_type[type] ?? 0}
            </Badge>
          ))}
        </div>

        {showBreakdown && (
          <ul className="workspace-studio-count-grid">
            {Object.entries(workspace.entity_counts_by_type).map(
              ([type, count]) => (
                <li key={type}>
                  <span>{type}</span>
                  <strong>{count}</strong>
                </li>
              ),
            )}
          </ul>
        )}
      </Card>

      <Card title="Recent Activity" padding="small">
        {workspace.recent_activity.length === 0 ? (
          <StatusMessage tone="info">No recent activity.</StatusMessage>
        ) : (
          <ul className="workspace-studio-list">
            {workspace.recent_activity.map((item) => (
              <li key={item.id}>
                <div>
                  <Badge tone="neutral">{item.type}</Badge>
                  <strong>{item.name}</strong>
                  <small>{formatTimestamp(item.modified_at)}</small>
                </div>

                {onOpenEntity && (
                  <Button
                    variant="ghost"
                    onClick={() =>
                      onOpenEntity({
                        id: item.id,
                        type: item.type,
                        name: item.name,
                        path: item.path,
                        data: {},
                      })
                    }
                  >
                    Open
                  </Button>
                )}
              </li>
            ))}
          </ul>
        )}
      </Card>

      <LastBuildCard lastBuild={workspace.last_build} />
    </div>
  );
}
