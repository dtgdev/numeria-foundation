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

/** v0.80.0 -- "Project References". Unlike `RefList` above (one
 * `entityType` shared by every row), `referenced` is heterogeneously
 * typed -- a Project can reference Characters, Books, Scenes, and
 * more all at once (see the brief's own mixed example list) -- so
 * each row shows its own type badge rather than relying on the
 * section title to imply one. */
function ReferencedList({
  refs,
  onOpenEntity,
}: {
  refs: ProjectRef[];
  onOpenEntity?: (entity: NumeriaEntity) => void;
}) {
  if (refs.length === 0) {
    return (
      <StatusMessage tone="info">
        No references declared yet -- use{" "}
        <code>forge project reference add</code> to declare what this
        Project intentionally uses.
      </StatusMessage>
    );
  }

  return (
    <ul className="workspace-studio-list">
      {refs.map((ref) => (
        <li key={ref.id}>
          <div>
            <Badge tone="neutral">{ref.type || "Entity"}</Badge>
            <strong>{ref.name}</strong>
            <small>{ref.id}</small>
          </div>

          {onOpenEntity && (
            <Button
              variant="ghost"
              onClick={() =>
                onOpenEntity({
                  id: ref.id,
                  type: ref.type || "",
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
 * v0.80.0 -- "Project References" adds a second, stricter view
 * alongside the v0.79.0 "visible Canon" counts above: "Referenced
 * Canon" (`ReferencedCanonCard` below), resolved through
 * `KnowledgeQuery.for_project()` and real `PROJECT_REFERENCES`
 * graph edges. Visible Canon = available to discover (everything
 * global, automatically); Referenced Canon = intentionally part of
 * this Project (explicit `PROJECT_REFERENCES` edges plus their
 * structural dependencies); Local Canon = created specifically
 * inside this Project. All three coexist -- this release doesn't
 * remove or narrow the v0.79.0 view, it adds the stricter one next
 * to it.
 */
export default function ProjectOverview({
  projectId,
  onBack,
  onOpenEntity,
}: ProjectOverviewProps) {
  const [project, setProject] = useState<ProjectDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showBreakdown, setShowBreakdown] = useState(false);

  useEffect(() => {
    let cancelled = false;

    setLoading(true);
    setError(null);
    setShowBreakdown(false);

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
        title="Canon Summary"
        description={`${project.total_entity_count} visible · ${project.referenced_entity_count} referenced · ${project.local_entity_count} local`}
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
          <Badge tone="brand">Global: {project.global_entity_count}</Badge>
          <Badge tone="creative">Local: {project.local_entity_count}</Badge>
        </div>

        {showBreakdown && (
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
        )}
      </Card>

      <Card
        title="Referenced Canon"
        description={`What this Project intentionally uses -- ${project.referenced_entity_count} referenced, ${project.dependency_entity_count} resolved dependencies`}
        padding="small"
      >
        <p className="workspace-studio-build-note">
          Visible Canon = available to discover. Referenced Canon =
          intentionally part of this Project. Local Canon = created
          specifically inside it.
        </p>

        <div className="workspace-studio-highlight-row">
          <Badge tone="brand">
            Referenced: {project.referenced_entity_count}
          </Badge>
          <Badge tone="neutral">
            Dependencies: {project.dependency_entity_count}
          </Badge>
          <Badge tone="creative">Local: {project.local_entity_count}</Badge>
        </div>

        <ReferencedList
          refs={project.referenced}
          onOpenEntity={onOpenEntity}
        />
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
