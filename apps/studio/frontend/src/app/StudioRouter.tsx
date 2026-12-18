import DashboardStudio from "../studios/DashboardStudio";
import ProductionCenter from "../studios/ProductionCenter";
import { ArtworkStudio } from "../studios/ArtworkStudio";
import { ArtworkStyleStudio } from "../studios/ArtworkStyleStudio";
import { CharacterAppearanceStudio } from "../studios/CharacterAppearanceStudio";
import { CompositionBibleStudio } from "../studios/CompositionBibleStudio";
import { QualityProfileStudio } from "../studios/QualityProfileStudio";
import { ScenePlanningStudio } from "../studios/ScenePlanningStudio";
import { BookStudio } from "../studios/BookStudio";
import DraftsStudio from "../studios/DraftsStudio/DraftsStudio";
import { StoryReel } from "../studios/StoryReel";
import { AnimationStudio } from "../studios/AnimationStudio";
import UniverseExplorer from "../studios/UniverseExplorer";
import { UniverseDiagnosticsStudio } from "../studios/UniverseDiagnosticsStudio";
import type { NumeriaEntity } from "../engine";
import { BuildStudio } from "../studios/BuildStudio";
import { CanonStudio } from "../studios/CanonStudio";
import { CharacterStudio } from "../studios/CharacterStudio";
import { StoryStudio } from "../studios/StoryStudio";
import { WorldStudio } from "../studios/WorldStudio";
import { ProductionStudio } from "../studios/ProductionStudio";
import type { ProductionFocus } from "../studios/ProductionStudio";
import { WorkspaceStudio } from "../studios/WorkspaceStudio";
import { GenerationProvidersStudio } from "../studios/GenerationProvidersStudio";
import { AssetManagementStudio } from "../studios/AssetManagementStudio";
import DraftsPanel from "../drafts/DraftsPanel";

interface StudioRouterProps {
  activeSection: string;
  onCreateRegion: () => void;
  onCreateCharacter: () => void;
  onAddRelationship: () => void;
  onCreateStory?: () => void;
  /** v3.9.1 -- "Direct Story Forge Entry" (Task 2, "Carry Hero Context
   * Automatically"). Distinct from `onCreateStory` above (the
   * existing zero-arg Story Forge toolbar/inline entry point) so
   * neither call site's behavior changes -- this one carries the
   * hero the learner clicked "Create Story" for from their own
   * Stories tab, straight through to `StudioApplication`'s shared
   * `SceneCreatorDialog` instance. */
  onCreateStoryForHero?: (
    character: NumeriaEntity,
  ) => void;
  onOpenEntity: (
    entity: NumeriaEntity,
  ) => void;
  onViewRelationships: (
    entity: NumeriaEntity,
  ) => void;
  /** v0.90.0 -- "Production Mission Control". Threaded straight
   * through to `ProductionStudio` so `StudioApplication` can switch
   * the shared Inspector to a Production-specific view. */
  onProductionFocusChange?: (
    focus: ProductionFocus | null,
  ) => void;
}

export default function StudioRouter({
  activeSection,
  onCreateRegion,
  onCreateCharacter,
  onAddRelationship,
  onCreateStory,
  onCreateStoryForHero,
  onOpenEntity,
  onViewRelationships,
  onProductionFocusChange,
}: StudioRouterProps) {
  switch (activeSection) {
    case "workspace":
      return <WorkspaceStudio onOpenEntity={onOpenEntity} />;

    case "production":
      return <ProductionStudio onFocusChange={onProductionFocusChange} />;

    case "diagnostics":
      return <UniverseDiagnosticsStudio />;

    case "explorer":
      return (
        <UniverseExplorer
          onOpenEntity={onOpenEntity}
          onViewRelationships={
            onViewRelationships
          }
        />
      );

    case "characters":
      return (
        <CharacterStudio
          onCreateCharacter={onCreateCharacter}
          onAddRelationship={onAddRelationship}
          onOpenEntity={onOpenEntity}
          onCreateStoryForHero={onCreateStoryForHero}
        />
      );

    case "stories":
      return (
        <StoryStudio
          onCreateStory={onCreateStory}
          onOpenEntity={onOpenEntity}
          onCreateStoryForHero={onCreateStoryForHero}
        />
      );

    case "scene-planning":
      return <ScenePlanningStudio />;

    case "world":
      return (
        <WorldStudio
          onCreateRegion={onCreateRegion}
        />
      );

    case "canon":
      return <CanonStudio />;

    case "artwork":
      return <ArtworkStudio />;

    case "artwork-style":
      return <ArtworkStyleStudio />;
    case "character-appearance":
      return <CharacterAppearanceStudio />;
    case "composition-bible":
      return <CompositionBibleStudio />;
    case "quality-profile":
      return <QualityProfileStudio />;

    case "books":
      return <BookStudio />;

    case "drafts":
      return <DraftsStudio />;

    case "reel":
      return <StoryReel />;

    case "animation":
      return <AnimationStudio />;

    case "generation":
      return <GenerationProvidersStudio />;

    case "assets":
      return <AssetManagementStudio />;

    case "build":
      return <BuildStudio onOpenEntity={onOpenEntity} />;

    case "production-center":
      // Studio Draft Lane (D4): "Drafts" (unsaved work) on Home, above
      // Continue Creating; "In Progress" stays its own Home section.
      return (
        <>
          <DraftsPanel />
          <ProductionCenter />
        </>
      );

    case "dashboard":
    default:
      return <DashboardStudio />;
  }
}
