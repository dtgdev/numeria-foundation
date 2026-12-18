import { useState } from "react";

import type {
  CanonEntity,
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
  SceneDraft,
} from "./api/scenes";

import {
  CharacterCreatorDialog,
  ConceptCreatorDialog,
  LivingStoryCanvas,
  RelationshipCreatorDialog,
} from "./components/creator";

import {
  AccountControl,
  StudioShell,
  WorkspaceProjectSelector,
} from "./components/layout";

import {
  Badge,
  Button,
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
import ContextPanel from "./components/contextPanel/ContextPanel";
import AmbiguousSelectionNotice from "./components/integrity/AmbiguousSelectionNotice";
import { useResumeHost } from "./drafts/useResumeHost";

export default function StudioApplication() {
  const {
    activeSection,
    setActiveSection,
    entities,
    selectedEntity,
    selectEntity,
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

  // Studio Draft Lane: Home "Resume" reopens the creator dialog that owns the draft.
  useResumeHost(["character", "scene"], (request) => {
    if (request.kind === "character") setCharacterCreatorOpen(true);
    else setSceneCreatorOpen(true);
  });

  // v3.9.1 -- "Direct Story Forge Entry" (Task 2, "Carry Hero Context
  // Automatically"). Set the instant a hero's Stories tab clicks
  // "Create Story" -- read by `<SceneCreatorDialog>` below to prefill
  // the Participants field and description with this hero, and
  // cleared on close/publish so the generic "+ Forge Story" toolbar
  // path (no hero context) is never affected by a stale value.
  const [
    sceneCreatorContext,
    setSceneCreatorContext,
  ] = useState<CanonEntity | null>(null);

  // v4.3.0 -- "Mathematical Story Grounding" (Task 3). Distinct
  // from `sceneCreatorContext` above: that one is an explicit
  // *hero*; this one is the Book the writer was looking at when
  // they clicked "+ Forge Story" with no hero chosen yet. Lets
  // `LivingStoryCanvas` auto-resolve a hero/symbol from the Book's
  // real cast instead of opening with zero surrounding context.
  const [
    sceneCreatorBookContext,
    setSceneCreatorBookContext,
  ] = useState<CanonEntity | null>(null);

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
    // v3.9.1 -- unused today but threaded through so a future
    // publish-time enhancement (e.g. auto-navigating into the Book
    // this Scene just attached to) doesn't need another signature
    // change -- `SceneCreatorDialog` already has this value on hand
    // at the moment it calls `onPublished`.
    _draft: SceneDraft,
  ) {
    await refreshStudio(scene.id);

    setSceneCreatorOpen(false);
    setSceneCreatorContext(null);
    setSceneCreatorBookContext(null);
  }

  function handleCreateStoryForHero(character: CanonEntity) {
    setSceneCreatorContext(character);
    setSceneCreatorBookContext(null);
    setSceneCreatorOpen(true);
  }

  function closeSceneCreator() {
    setSceneCreatorOpen(false);
    setSceneCreatorContext(null);
    setSceneCreatorBookContext(null);
  }

  // v3.9.1 -- both pre-existing generic "+ Forge Story" entry points
  // (this toolbar button and StoryStudio's own inline button, wired
  // below via `onCreateStory`) route through this rather than a bare
  // `setSceneCreatorOpen(true)`, so a hero context left over from an
  // earlier "Create Story for <Hero>" click can never leak into an
  // unrelated, hero-less Scene creation.
  function openGenericSceneCreator(bookContext?: CanonEntity) {
    setSceneCreatorContext(null);
    setSceneCreatorBookContext(bookContext ?? null);
    setSceneCreatorOpen(true);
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
          onClick={() => openGenericSceneCreator()}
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

  // v0.90.0 -- "Production Mission Control", superseded in shape by
  // v1.14.1 -- "Progressive Disclosure Context Panel": while
  // Production Studio is active and has a focused Production, the
  // Context Panel switches to a Production-specific view instead of
  // the generic entity view -- same "the panel should always follow
  // the user's current focus" rule as before, just rendered by
  // `ContextPanel`/`contextPanelProfile.ts` now instead of JSX inlined
  // directly here.
  const isProductionFocused =
    activeSection === "production" && productionFocus !== null;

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
        contextPanel={
          <ContextPanel
            productionFocus={productionFocus}
            isProductionFocused={isProductionFocused}
            onAddRelationship={() => setRelationshipCreatorOpen(true)}
            onOpenCanonExplorer={() => setActiveSection("canon")}
          />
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
        <AmbiguousSelectionNotice />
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
              // v4.37.0 -- Locations open the Mathematical Atlas
              // (World Forge), not the generic Canon browser --
              // same intent-correctness rule as v4.36.0.
              case "Location":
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
          onCreateStory={openGenericSceneCreator}
          onCreateStoryForHero={handleCreateStoryForHero}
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

      {/* v3.9.2 -- "The Living Story Canvas" replaces the old
          "Forge a Story Scene" modal (`SceneCreatorDialog`) as the
          Studio's own Story Forge presentation -- same validate/
          publish/AI infrastructure underneath (Task 9), a cinematic
          full-screen journey instead of a dialog on top. */}
      <LivingStoryCanvas
        open={sceneCreatorOpen}
        character={sceneCreatorContext}
        bookContext={sceneCreatorBookContext}
        onClose={closeSceneCreator}
        onPublished={handleScenePublished}
      />
    </>
  );
}
