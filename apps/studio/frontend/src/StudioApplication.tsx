import { useState } from "react";

import type {
  CanonSummary,
  PublishedCharacter,
} from "./api";

import { refreshGraph } from "./api";

import type {
  PublishedRelationship,
} from "./api/relationships";

import type {
  PublishedRegion,
} from "./api/world";

import type {
  PublishedConcept,
} from "./api/concepts";

import type {
  PublishedScene,
} from "./api/scenes";

import {
  CharacterCreatorDialog,
  ConceptCreatorDialog,
  RelationshipCreatorDialog,
  SceneCreatorDialog,
} from "./components/creator";

import {
  AccountControl,
  StudioShell,
  WorkspaceProjectSelector,
} from "./components/layout";

import {
  Badge,
  Button,
  Card,
  Icon,
  StatusMessage,
} from "./components/ui";

import {
  RegionCreatorDialog,
} from "./components/world";

import {
  useStudio,
} from "./hooks";

import StudioRouter from "./app/StudioRouter";
import type { ProductionFocus } from "./studios/ProductionStudio";

export default function StudioApplication() {
  const {
    activeSection,
    setActiveSection,
    entities,
    selectedEntity,
    selectEntity,
    neighborData,
    loading,
    error,
    loadStudio,
    refreshStudio,
    // v0.93.0 -- "Workspace Studio Polish". A clicked Canon Summary/
    // Referenced Canon chip (`ProjectOverview.tsx`) sets this; shown
    // as an always-visible banner (next to "Refresh Canon", in the
    // shell's `refreshAction` slot) regardless of which section it
    // navigated to, with a one-click way back to the unfiltered view.
    projectFilter,
    setProjectFilter,
  } = useStudio();

  // "Refresh Canon" -- the backend caches its whole in-memory Canon
  // graph and only invalidates it from Studio's own creator/write
  // endpoints (see `refreshGraph()` in `api.ts`). Most of this
  // project's real Canon content is authored by directly editing
  // `knowledge/**\/entity.yaml` rather than through a creator dialog,
  // so a running Studio session can silently go stale (e.g. new
  // Artwork/Character fields added by hand don't appear until this is
  // called or the backend restarts). This state drives a small,
  // always-visible header action so that's a one-click fix instead of
  // a manual curl/restart.
  const [
    refreshState,
    setRefreshState,
  ] = useState<"idle" | "loading" | "success" | "error">("idle");

  // Surfaces the post-refresh totals directly in the UI (rather than
  // just a bare "success") -- this makes the *backend's* view of the
  // Canon self-diagnosable without a curl/DevTools round-trip: if
  // this reports far fewer entities/relationships than expected, the
  // backend process itself is reading a smaller/stale Canon (wrong
  // git branch or worktree checked out, most likely -- this repo's
  // real content only exists on `feature/world-studio`; `main` is
  // ~100+ commits behind), not something a UI refetch can fix.
  const [
    refreshSummary,
    setRefreshSummary,
  ] = useState<CanonSummary | null>(null);

  async function handleRefreshCanon() {
    setRefreshState("loading");

    try {
      const summary = await refreshGraph();
      setRefreshSummary(summary);
      await refreshStudio(selectedEntity?.id);
      setRefreshState("success");
    } catch {
      setRefreshSummary(null);
      setRefreshState("error");
    }
  }

  const [
    characterCreatorOpen,
    setCharacterCreatorOpen,
  ] = useState(false);

  const [
    relationshipCreatorOpen,
    setRelationshipCreatorOpen,
  ] = useState(false);

  const [
    regionCreatorOpen,
    setRegionCreatorOpen,
  ] = useState(false);

  const [
    conceptCreatorOpen,
    setConceptCreatorOpen,
  ] = useState(false);

  const [
    sceneCreatorOpen,
    setSceneCreatorOpen,
  ] = useState(false);

  // v0.90.0 -- "Production Mission Control": lifted from
  // `ProductionStudio` via `onProductionFocusChange`, the same
  // callback-lifting shape `onOpenEntity`/`onViewRelationships`
  // already use -- drives the Inspector's Production-specific view
  // below instead of the generic entity-JSON dump every other
  // section falls back to.
  const [
    productionFocus,
    setProductionFocus,
  ] = useState<ProductionFocus | null>(null);

  async function handleCharacterPublished(
    character: PublishedCharacter,
  ) {
    await refreshStudio(character.id);

    setCharacterCreatorOpen(false);
  }

  async function handleRelationshipPublished(
    relationship: PublishedRelationship,
  ) {
    await refreshStudio(
      relationship.source,
    );

    setRelationshipCreatorOpen(false);
  }

  async function handleRegionPublished(
    region: PublishedRegion,
  ) {
    await refreshStudio(region.id);

    setRegionCreatorOpen(false);
  }

  async function handleConceptPublished(
    concept: PublishedConcept,
  ) {
    await refreshStudio(concept.id);

    setConceptCreatorOpen(false);
  }

  async function handleScenePublished(
    scene: PublishedScene,
  ) {
    await refreshStudio(scene.id);

    setSceneCreatorOpen(false);
  }

  function renderToolbar() {
    if (activeSection === "world") {
      return (
        <Button
          onClick={() =>
            setRegionCreatorOpen(true)
          }
        >
          + Create Region
        </Button>
      );
    }

    if (
      activeSection ===
      "relationships"
    ) {
      return (
        <Button
          onClick={() =>
            setRelationshipCreatorOpen(
              true,
            )
          }
          disabled={!selectedEntity}
        >
          + Add Relationship
        </Button>
      );
    }

    if (
      activeSection ===
      "characters"
    ) {
      return (
        <Button
          onClick={() =>
            setCharacterCreatorOpen(
              true,
            )
          }
        >
          + Create Character
        </Button>
      );
    }

    if (activeSection === "build") {
      // Build Studio has its own "Run Compile" action inside its
      // own header -- the global Add Relationship / Create Character
      // toolbar buttons don't apply here.
      return null;
    }

    if (activeSection === "production") {
      // v0.90.0: same reasoning as Build Studio above -- Production
      // Studio's own "+ New Production" button (inside its list
      // panel) is the one create action that applies here; the
      // generic Add Relationship / Create Character buttons were
      // previously falling through to the default case below and
      // sitting redundantly beside it.
      return null;
    }

    if (activeSection === "stories") {
      // v0.30.0 -- "Canon Authoring": Story Forge's own "+ Forge
      // Story" button (rendered inline by StoryStudio itself when no
      // story is selected) and this toolbar button both open the
      // same SceneCreatorDialog.
      return (
        <Button
          onClick={() => setSceneCreatorOpen(true)}
        >
          + Forge Story
        </Button>
      );
    }

    if (activeSection === "canon") {
      // v0.30.0 -- Concept creation lives here rather than its own
      // studio section: Concepts don't have a dedicated Forge the
      // way Characters/Regions do, and Canon Explorer is already the
      // generic browser for every canon object type.
      return (
        <>
          <Button
            variant="secondary"
            onClick={() =>
              setRelationshipCreatorOpen(true)
            }
            disabled={!selectedEntity}
          >
            + Add Relationship
          </Button>

          <Button
            variant="secondary"
            onClick={() => setConceptCreatorOpen(true)}
          >
            + Create Concept
          </Button>

          <Button
            onClick={() =>
              setCharacterCreatorOpen(true)
            }
          >
            + Create Character
          </Button>
        </>
      );
    }

    return (
      <>
        <Button
          variant="secondary"
          onClick={() =>
            setRelationshipCreatorOpen(
              true,
            )
          }
          disabled={!selectedEntity}
        >
          + Add Relationship
        </Button>

        <Button
          onClick={() =>
            setCharacterCreatorOpen(
              true,
            )
          }
        >
          + Create Character
        </Button>
      </>
    );
  }

  // v0.90.0 -- "Production Mission Control": while Production Studio
  // is active and has a focused Production, the Inspector switches to
  // a Production-specific view instead of the generic entity-JSON
  // dump below -- "the Inspector should always follow the user's
  // current focus," per the brief. Every other section's behavior is
  // completely unchanged.
  const isProductionFocused =
    activeSection === "production" && productionFocus !== null;

  function productionJobTone(status: string): "brand" | "success" | "danger" | "warning" | "neutral" {
    if (status === "succeeded") return "success";
    if (status === "failed") return "danger";
    if (status === "blocked" || status === "superseded") return "warning";
    if (status === "running" || status === "claimed") return "brand";
    return "neutral";
  }

  const inspectorTitle = isProductionFocused
    ? productionFocus!.name
    : selectedEntity?.name ?? "Nothing Selected";

  const inspectorDescription = isProductionFocused
    ? `Production · ${productionFocus!.productionId}`
    : selectedEntity
      ? `${selectedEntity.type} · ${selectedEntity.id}`
      : "Select a canon object to inspect it.";

  const inspectorContent = isProductionFocused ? (
    <>
      <Badge tone={productionFocus!.overallReady ? "success" : "warning"}>
        {productionFocus!.overallReady ? "Ready" : "In Progress"}
      </Badge>

      <Card title="Status" padding="small">
        <p>
          {productionFocus!.overallPercent}% -- Book: {productionFocus!.bookTitle}
        </p>
      </Card>

      <Card title="Current Stage" padding="small">
        <p>
          {productionFocus!.currentStage
            ? productionFocus!.currentStage.charAt(0).toUpperCase() +
              productionFocus!.currentStage.slice(1)
            : "--"}
        </p>
      </Card>

      {productionFocus!.warnings.length > 0 && (
        <Card title="Warnings" padding="small">
          <ul className="numeria-inspector-list">
            {productionFocus!.warnings.map((warning, index) => (
              <li key={index}>{warning.message}</li>
            ))}
          </ul>
        </Card>
      )}

      <Card title="Current Job" padding="small">
        {productionFocus!.currentJob ? (
          <p>
            <Badge tone={productionJobTone(productionFocus!.currentJob.status)}>
              {productionFocus!.currentJob.status}
            </Badge>{" "}
            {productionFocus!.currentJob.action_label}
          </p>
        ) : (
          <p className="empty-message">
            No jobs yet -- approve the recommended next step to queue one.
          </p>
        )}
      </Card>

      <Card title="Recent Activity" padding="small">
        {productionFocus!.recentJobs.length > 0 ? (
          <ul className="numeria-inspector-list">
            {productionFocus!.recentJobs.map((job) => (
              <li key={job.job_id}>
                <Badge tone={productionJobTone(job.status)}>{job.status}</Badge>{" "}
                {job.action_label}
              </li>
            ))}
          </ul>
        ) : (
          <p className="empty-message">No activity yet.</p>
        )}
      </Card>
    </>
  ) : selectedEntity ? (
    <>
      <Badge tone="brand">
        {selectedEntity.type}
      </Badge>

      <Card
        title="Source"
        padding="small"
      >
        <code>
          {selectedEntity.path}
        </code>
      </Card>

      <Card
        title="Relationships"
        padding="small"
      >
        <p>
          {neighborData
            ?.relationships.length ??
            0}
          {" "}
          connected edges
        </p>
      </Card>

      <Card
        title="Canonical Data"
        padding="small"
      >
        <pre className="studio-inspector-json">
          {JSON.stringify(
            selectedEntity.data,
            null,
            2,
          )}
        </pre>
      </Card>
    </>
  ) : (
    <p className="empty-message">
      Select an object from Canon Studio.
    </p>
  );

  const inspectorActions = isProductionFocused
    ? undefined
    : selectedEntity ? (
      <>
        <Button
          fullWidth
          onClick={() =>
            setRelationshipCreatorOpen(
              true,
            )
          }
        >
          + Add Relationship
        </Button>

        <Button
          fullWidth
          variant="secondary"
          onClick={() =>
            setActiveSection("canon")
          }
        >
          Open in Canon Explorer
        </Button>
      </>
    ) : undefined;

  if (loading) {
    return (
      <main className="center-state">
        Loading Numeria Studio Genesis...
      </main>
    );
  }

  if (error) {
    return (
      <main className="center-state error-state">
        <div>
          <h1>Numeria Studio</h1>

          <p>{error}</p>

          <Button
            onClick={() =>
              void loadStudio()
            }
          >
            Try Again
          </Button>
        </div>
      </main>
    );
  }

  return (
    <>
      <StudioShell
        activeSection={activeSection}
        onSectionChange={
          setActiveSection
        }
        inspectorTitle={
          inspectorTitle
        }
        inspectorDescription={
          inspectorDescription
        }
        inspectorContent={
          inspectorContent
        }
        inspectorActions={
          inspectorActions
        }
        toolbar={renderToolbar()}
        contextSelector={<WorkspaceProjectSelector />}
        accountControl={<AccountControl />}
        refreshAction={
          <>
            {projectFilter && (
              <div className="numeria-project-filter-banner">
                <Badge tone="brand">
                  {projectFilter.entityType} filtered to{" "}
                  {projectFilter.projectName}
                </Badge>
                <Button
                  variant="ghost"
                  onClick={() => setProjectFilter(null)}
                >
                  Clear filter
                </Button>
              </div>
            )}

            <div className="genesis-refresh-canon">
            <Button
              variant="ghost"
              onClick={handleRefreshCanon}
              disabled={refreshState === "loading"}
              title="Re-parse the Canon from disk -- content added by directly editing knowledge/**/entity.yaml doesn't appear until this runs."
            >
              <Icon
                name="refresh"
                size={15}
                className={
                  refreshState === "loading"
                    ? "numeria-icon-spinning"
                    : ""
                }
              />
              {refreshState === "loading"
                ? "Refreshing..."
                : "Refresh Canon"}
            </Button>

            {refreshState === "success" && refreshSummary && (
              <StatusMessage tone="success">
                Canon refreshed: {refreshSummary.entities} entities,{" "}
                {refreshSummary.relationships} relationships.
              </StatusMessage>
            )}

            {refreshState === "error" && (
              <StatusMessage tone="danger">
                Refresh failed -- is the backend running?
              </StatusMessage>
            )}
            </div>
          </>
        }
      >
        <StudioRouter
          activeSection={activeSection}
          onOpenEntity={(entity) => {
            selectEntity(entity.id);

            switch (entity.type) {
              case "Character":
                setActiveSection(
                  "characters",
                );
                break;

              case "Story":
              case "Scene":
              case "Book":
                setActiveSection(
                  "stories",
                );
                break;

              case "World":
              case "Region":
                setActiveSection(
                  "world",
                );
                break;

              default:
                setActiveSection(
                  "canon",
                );
            }
          }}
          onViewRelationships={(entity) => {
            selectEntity(entity.id);
            setActiveSection(
              "relationships",
            );
          }}
          onCreateRegion={() =>
            setRegionCreatorOpen(true)
          }
          onCreateCharacter={() =>
            setCharacterCreatorOpen(true)
          }
          onAddRelationship={() =>
            setRelationshipCreatorOpen(true)
          }
          onCreateStory={() =>
            setSceneCreatorOpen(true)
          }
          onProductionFocusChange={setProductionFocus}
        />
      </StudioShell>

      <CharacterCreatorDialog
        open={characterCreatorOpen}
        onClose={() =>
          setCharacterCreatorOpen(
            false,
          )
        }
        onPublished={
          handleCharacterPublished
        }
      />

      <RelationshipCreatorDialog
        open={
          relationshipCreatorOpen
        }
        sourceEntity={selectedEntity}
        entities={entities}
        onClose={() =>
          setRelationshipCreatorOpen(
            false,
          )
        }
        onPublished={
          handleRelationshipPublished
        }
      />

      <RegionCreatorDialog
        open={regionCreatorOpen}
        onClose={() =>
          setRegionCreatorOpen(false)
        }
        onPublished={
          handleRegionPublished
        }
      />

      <ConceptCreatorDialog
        open={conceptCreatorOpen}
        onClose={() =>
          setConceptCreatorOpen(false)
        }
        onPublished={
          handleConceptPublished
        }
      />

      <SceneCreatorDialog
        open={sceneCreatorOpen}
        onClose={() =>
          setSceneCreatorOpen(false)
        }
        onPublished={
          handleScenePublished
        }
      />
    </>
  );
}
