import { useEffect, useState } from "react";

import { Badge, Button, Card, StatusMessage } from "../../components/ui";

import type { NumeriaEntity } from "../../engine";

import {
  getProjectSummary,
  type ProjectDetail,
  type ProjectRef,
} from "../../api/workspaceStudio";

import LastBuildCard from "./LastBuildCard";

interface ProjectOverviewProps {
  projectId: string;
  onBack: () => void;
  onOpenEntity?: (entity: NumeriaEntity) => void;
}

function RefList({
  title,
  entityType,
  refs,
  onOpenEntity,
}: {
  title: string;
  entityType: string;
  refs: ProjectRef[];
  onOpenEntity?: (entity: NumeriaEntity) => void;
}) {
  return (
    <Card title={title} padding="small">
      {refs.length === 0 ? (
        <StatusMessage tone="info">None in this Project yet.</StatusMessage>
      ) : (
        <ul className="workspace-studio-list">
          {refs.map((ref) => (
            <li key={ref.id}>
              <div>
                <strong>{ref.name}</strong>
                <small>{ref.id}</small>
              </div>

              {onOpenEntity && (
                <Button
                  variant="ghost"
                  onClick={() =>
                    onOpenEntity({
                      id: ref.id,
                      type: entityType,
                      name: ref.name,
                      path: "",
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
  );
}

/**
 * v0.79.0 -- "Workspace & Project Studio". The Project-level
 * drill-down: details, Books/Stories/Reels visible to this Project,
 * global-vs-local Canon counts, and the Foundation's last build.
 * Reached by selecting a Project from `WorkspaceOverview` (or
 * directly via a deep-linked `activeProjectId`, see
 * `WorkspaceProjectSelector`'s docstring) -- resolved through the
 * real backend `/api/projects/{id}/summary` endpoint, which itself
 * goes through `KnowledgeQuery.in_project()` -- the same v0.78.0
 * ("Workspace Foundation") global-vs-local resolution CLI's `forge
 * project` commands use, not a client-side approximation.
 *
 * "Referenced/local Canon counts" (per the brief) is honestly
 * reframed here as global-vs-local: every entity visible to this
 * Project is either local to it (carries `project: {id: ...}`) or
 * global Canon shared by every Project -- there's no real reference
 * mechanism yet (that's v0.80.0, "Project References").
 */
export default function ProjectOverview({
  projectId,
  onBack,
  onOpenEntity,
}: ProjectOverviewProps) {
  const [project, setProject] = useState<ProjectDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;

    setLoading(true);
    setError(null);

    getProjectSummary(projectId)
      .then((detail) => {
        if (!cancelled) setProject(detail);
      })
      .catch((err) => {
        if (!cancelled) {
          setError(
            err instanceof Error
              ? err.message
              : "Failed to load the Project.",
          );
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [projectId]);

  if (loading) {
    return <p>Loading Project…</p>;
  }

  if (error || !project) {
    return (
      <StatusMessage tone="danger">
        {error ?? "Project not found."}
      </StatusMessage>
    );
  }

  return (
    <div className="workspace-studio">
      <div className="workspace-studio-back">
        <Button variant="ghost" onClick={onBack}>
          ← Back to {project.workspace_name || "Workspace"}
        </Button>
      </div>

      <Card
        title={project.name}
        description={project.description ?? undefined}
        padding="small"
        className="workspace-studio-header"
      >
        <div className="workspace-studio-meta">
          <span>
            <strong>Slug</strong> {project.slug}
          </span>
          <span>
            <strong>ID</strong> {project.id}
          </span>
          <span>
            <strong>Workspace</strong> {project.workspace_name}
          </span>
        </div>
      </Card>

      <Card
        title="Canon Counts"
        description={`${project.total_entity_count} total entities visible to this Project`}
        padding="small"
      >
        <div className="workspace-studio-highlight-row">
          <Badge tone="brand">
            Global: {project.global_entity_count}
          </Badge>
          <Badge tone="creative">
            Local: {project.local_entity_count}
          </Badge>
        </div>

        <ul className="workspace-studio-count-grid">
          {Object.entries(project.entity_counts_by_type).map(
            ([type, count]) => (
              <li key={type}>
                <span>{type}</span>
                <strong>{count}</strong>
              </li>
            ),
          )}
        </ul>
      </Card>

      <RefList
        title="Books"
        entityType="Book"
        refs={project.books}
        onOpenEntity={onOpenEntity}
      />

      <RefList
        title="Stories"
        entityType="Scene"
        refs={project.stories}
        onOpenEntity={onOpenEntity}
      />

      <RefList
        title="Reels"
        entityType="Reel"
        refs={project.reels}
        onOpenEntity={onOpenEntity}
      />

      <LastBuildCard lastBuild={project.last_build} />
    </div>
  );
}
