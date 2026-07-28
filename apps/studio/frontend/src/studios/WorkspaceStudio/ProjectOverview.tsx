import { useEffect, useState } from "react";

import { Badge, Button, Card, StatusMessage } from "../../components/ui";

import type { NumeriaEntity } from "../../engine";

import { useStudio } from "../../hooks";
import type { ProjectFilter } from "../../state/StudioContext";
import type { StudioSection } from "../../app/StudioRegistry";

import {
  getProjectSummary,
  type BookCard as BookCardData,
  type ProjectDetail,
  type ProjectRef,
  type StoryCard as StoryCardData,
} from "../../api/workspaceStudio";

import LastBuildCard from "./LastBuildCard";

interface ProjectOverviewProps {
  projectId: string;
  onBack: () => void;
  onOpenEntity?: (entity: NumeriaEntity) => void;
}

/** v0.93.0 -- "Workspace Studio Polish". Where a clicked Canon
 * Summary/Referenced Canon chip should land: the entity type's own
 * specialized Studio when one exists and can show a project-scoped
 * list (`scopedEntities` in `StudioContext.tsx`), Canon Studio
 * otherwise -- `filteredEntities` there already respects the same
 * `projectFilter`, so every type gets a real filtered view, just not
 * always its prettiest one. */
function sectionForEntityType(entityType: string): StudioSection {
  switch (entityType) {
    case "Artwork":
    case "ArtworkTake":
      return "artwork";
    case "Book":
    case "BookPage":
      return "books";
    case "Reel":
      return "reel";
    case "AnimationDirection":
      return "animation";
    case "Character":
      return "characters";
    case "Scene":
      return "stories";
    default:
      return "canon";
  }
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

/** v0.93.0 -- suggestion #3 ("Books should become cards"). Real
 * per-Book production signal instead of a bare name -- scene count,
 * how many of those scenes already have published artwork/approved
 * narration, and whether the Book's Reel has an authored Animation
 * Direction. `resolvable === false` means `resolve_book()` couldn't
 * walk this Book yet (no `page_ids`, an unresolved Scene, etc.) --
 * shown honestly rather than hidden, since the Book itself is still
 * real Canon. */
function BookCards({
  books,
  onOpenEntity,
}: {
  books: BookCardData[];
  onOpenEntity?: (entity: NumeriaEntity) => void;
}) {
  if (books.length === 0) {
    return (
      <StatusMessage tone="info">None in this Project yet.</StatusMessage>
    );
  }

  return (
    <ul className="workspace-studio-card-grid">
      {books.map((book) => (
        <li key={book.id} className="workspace-studio-entity-card">
          <div className="workspace-studio-entity-card-glyph">📘</div>

          <div className="workspace-studio-entity-card-body">
            <strong>{book.name}</strong>
            <small>{book.id}</small>

            {book.resolvable ? (
              <div className="workspace-studio-entity-card-stats">
                <span>
                  {book.scene_count} scene{book.scene_count === 1 ? "" : "s"}
                </span>
                <span>{book.artwork_ready_count} artwork ready</span>
                <span>{book.narration_ready_count} narration ready</span>
                <Badge tone={book.animation_ready ? "success" : "neutral"}>
                  Animation {book.animation_ready ? "✓" : "—"}
                </Badge>
              </div>
            ) : (
              <StatusMessage tone="warning">
                Not composed yet -- no page_ids.
              </StatusMessage>
            )}
          </div>

          {onOpenEntity && (
            <Button
              variant="ghost"
              onClick={() =>
                onOpenEntity({
                  id: book.id,
                  type: "Book",
                  name: book.name,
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

/** v0.93.0 -- suggestion #4 ("Stories"). Same idea as `BookCards`,
 * for Scenes: owning Book/scene number plus the same three readiness
 * signals Production Studio's own dashboard checks -- Artwork/Voice/
 * Animation. `animation_ready` is inherited from the owning Book's
 * Reel (Animation Direction is authored once per Reel, not per
 * Scene) -- see the backend `StoryCard` model's docstring. */
function StoryCards({
  stories,
  onOpenEntity,
}: {
  stories: StoryCardData[];
  onOpenEntity?: (entity: NumeriaEntity) => void;
}) {
  if (stories.length === 0) {
    return (
      <StatusMessage tone="info">None in this Project yet.</StatusMessage>
    );
  }

  return (
    <ul className="workspace-studio-card-grid">
      {stories.map((story) => (
        <li key={story.id} className="workspace-studio-entity-card">
          <div className="workspace-studio-entity-card-glyph">🎬</div>

          <div className="workspace-studio-entity-card-body">
            <strong>{story.name}</strong>
            <small>
              {story.book_name
                ? `${story.book_name}${
                    story.scene_number ? ` · Scene ${story.scene_number}` : ""
                  }`
                : "Not yet composed into a Book"}
            </small>

            <div className="workspace-studio-entity-card-stats">
              <Badge tone={story.artwork_ready ? "success" : "neutral"}>
                Artwork {story.artwork_ready ? "✓" : "—"}
              </Badge>
              <Badge tone={story.voice_ready ? "success" : "neutral"}>
                Voice {story.voice_ready ? "✓" : "—"}
              </Badge>
              <Badge tone={story.animation_ready ? "success" : "neutral"}>
                Animation {story.animation_ready ? "✓" : "—"}
              </Badge>
            </div>
          </div>

          {onOpenEntity && (
            <Button
              variant="ghost"
              onClick={() =>
                onOpenEntity({
                  id: story.id,
                  type: "Scene",
                  name: story.name,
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

/** v0.93.0 -- suggestion #2 ("Referenced Canon deserves more visual
 * emphasis"). A dependency-flow layout -- Project -> References ->
 * one column per entity type -- instead of a flat list, using the
 * same `referenced_ids_by_type` grouping the clickable chips below
 * use, so each type-column is itself clickable (opens that type's
 * Studio, filtered to exactly these referenced ids). */
function ReferencedFlow({
  project,
  onChipClick,
}: {
  project: ProjectDetail;
  onChipClick: (entityType: string, ids: string[]) => void;
}) {
  const groups = Object.entries(project.referenced_ids_by_type);

  if (groups.length === 0) {
    return (
      <StatusMessage tone="info">
        No references declared yet -- use{" "}
        <code>forge project reference add</code> to declare what this
        Project intentionally uses.
      </StatusMessage>
    );
  }

  return (
    <div className="workspace-studio-flow">
      <div className="workspace-studio-flow-node workspace-studio-flow-root">
        {project.name}
      </div>

      <div className="workspace-studio-flow-arrow">↓ references</div>

      <div className="workspace-studio-flow-row">
        {groups.map(([type, ids]) => (
          <button
            key={type}
            type="button"
            className="workspace-studio-flow-node workspace-studio-flow-chip"
            onClick={() => onChipClick(type, ids)}
          >
            <strong>{type}</strong>
            <span>{ids.length}</span>
          </button>
        ))}
      </div>
    </div>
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
 * Canon" (`ReferencedFlow` below), resolved through
 * `KnowledgeQuery.for_project()` and real `PROJECT_REFERENCES`
 * graph edges.
 *
 * v0.93.0 -- "Workspace Studio Polish" turns this from a read-only
 * summary into navigation: Canon Summary/Referenced Canon chips are
 * clickable (`handleChipClick` sets `StudioContext`'s `projectFilter`
 * and jumps to the relevant Studio -- see `sectionForEntityType`'s
 * docstring), Books/Stories render as real production-status cards
 * (`BookCards`/`StoryCards`) instead of bare name rows, Referenced
 * Canon gets the dependency-flow treatment (`ReferencedFlow`), and
 * `LastBuildCard` grows a real health-indicator read (see that
 * file's own docstring).
 */
export default function ProjectOverview({
  projectId,
  onBack,
  onOpenEntity,
}: ProjectOverviewProps) {
  const { setActiveSection, setSelectedType, setProjectFilter } =
    useStudio();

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

  function handleChipClick(entityType: string, ids: string[]) {
    if (!project) return;

    const filter: ProjectFilter = {
      projectId: project.id,
      projectName: project.name,
      entityType,
      entityIds: new Set(ids),
    };

    setProjectFilter(filter);
    setSelectedType(entityType);
    setActiveSection(sectionForEntityType(entityType));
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
        description={`${project.total_entity_count} visible · ${project.referenced_entity_count} referenced · ${project.local_entity_count} local -- click a type to open it filtered to this Project`}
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
          <ul className="workspace-studio-count-grid workspace-studio-count-grid-clickable">
            {Object.entries(project.entity_counts_by_type).map(
              ([type, count]) => (
                <li key={type}>
                  <button
                    type="button"
                    onClick={() =>
                      handleChipClick(
                        type,
                        project.entity_ids_by_type[type] ?? [],
                      )
                    }
                    title={`Open ${type} filtered to ${project.name}`}
                  >
                    <span>{type}</span>
                    <strong>{count}</strong>
                  </button>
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

        <ReferencedFlow project={project} onChipClick={handleChipClick} />
      </Card>

      <Card title="Books" padding="small">
        <BookCards books={project.books} onOpenEntity={onOpenEntity} />
      </Card>

      <Card title="Stories" padding="small">
        <StoryCards stories={project.stories} onOpenEntity={onOpenEntity} />
      </Card>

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
