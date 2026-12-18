import type { IconName } from "../components/ui";

export type StudioSection =
  | "production-center"
  | "dashboard"
  | "workspace"
  | "production"
  | "diagnostics"
  | "explorer"
  | "characters"
  | "stories"
  | "scene-planning"
  | "world"
  | "canon"
  | "relationships"
  | "artwork"
  | "books"
  | "reel"
  | "animation"
  | "artwork-style"
  | "character-appearance"
  | "composition-bible"
  | "quality-profile"
  | "drafts"
  | "generation"
  | "assets"
  | "build";

/** v4.26.0 -- "Creative Studio Identity & Navigation". The rail is
 * organized as a creative campus: departments an artist thinks in
 * (Create / Produce / Discover / Universe / Operations), not software
 * module categories. Operations stays fully available but visually
 * de-emphasized and collapsed by default -- see StudioNavigation. */
export type NavGroup =
  | "create"
  | "produce"
  | "discover"
  | "universe"
  | "operations";

export const NAV_GROUP_LABELS: Record<NavGroup, string> = {
  create: "Create",
  produce: "Produce",
  discover: "Discover",
  universe: "Universe",
  operations: "Operations",
};

/** Department rendering order for the rail -- creation first,
 * infrastructure last. */
export const NAV_GROUP_ORDER: readonly NavGroup[] = [
  "create",
  "produce",
  "discover",
  "universe",
  "operations",
];

/** Per-department accent, from the same governed palette tokens the
 * rest of the design system uses -- drives the rail's group label
 * tint and each Studio's subtle shell wash (v4.26.0 "atmosphere, not
 * graphics"). */
/** Kept in sync by hand with tokens.css's --numeria-dept-* custom
 * properties (v4.27.0) -- TS cannot read CSS custom properties. */
export const NAV_GROUP_ACCENTS: Record<NavGroup, string> = {
  create: "#f4b942", // story gold -- forges
  produce: "#7b61ff", // discovery purple -- the art/film departments
  discover: "#2dd4ff", // aurora cyan -- exploration
  universe: "#4f7cff", // canon blue -- the law of the universe
  operations: "#8b93a7", // neutral -- de-emphasized infrastructure
};

/** v0.98.3 -- "Next Navigation Evolution" (product feedback: "making
 * the section headers more visually distinct... as more modules are
 * added, it will improve navigation"). A single decorative glyph per
 * group label, purely visual -- unlike `IconName`/`Icon.tsx` (the
 * curated monochrome SVG set used for every per-Studio nav icon),
 * this is deliberately a small, isolated exception scored the same
 * way `Icon.tsx`'s own docstring already carves out for a handful of
 * "decorative emoji... cataloged as deliberately deferred": four
 * fixed section dividers, not a per-entity icon that could grow
 * without bound. */
export const NAV_GROUP_ICONS: Record<NavGroup, string> = {
  create: "\u270d\ufe0f",
  produce: "\ud83c\udfac",
  discover: "\ud83d\udd2d",
  universe: "\ud83c\udf0c",
  operations: "\ud83c\udfed",
};

export interface StudioDefinition {
  id: StudioSection;
  title: string;
  icon: IconName;
  description: string;
  //  Feedback pass (frontend.pdf review): "The sidebar is getting
  //  large... I'd introduce visual grouping. No functionality
  //  changes. Just easier scanning." `group` drives
  //  `StudioNavigation`'s section labels/dividers only -- it changes
  //  no routing, no `StudioSection` id, nothing `StudioRouter.tsx`
  //  or any other consumer of `STUDIOS`/`getStudio()` depends on.
  group: NavGroup;
}

export const STUDIOS: StudioDefinition[] = [
  {
    // v6.0.0 -- "Producer-First Architecture". The new front door:
    // `/studio` now resolves here instead of Mission Control (see
    // `app/router.ts`). "Users create Productions. Studios simply
    // help complete them." -- one "Continue Creating" list of
    // Characters and Books, each with one Continue action that opens
    // the right specialist Studio. Mission Control is untouched and
    // still reachable at `/dashboard` and from this same rail below.
    id: "production-center",
    title: "Production Center",
    icon: "production",
    description: "Continue creating",
    group: "discover",
  },
  {
    id: "dashboard",
    title: "Mission Control",
    icon: "dashboard",
    description: "The universe today",
    group: "discover",
  },
  {
    // v4.30.0 -- "Creative Draft Manager". Sits right after Mission
    // Control in Discover: the answer to "what was I working on?",
    // aggregating every unfinished creative asset the Canon can
    // honestly identify (see src/workflow/draftInventory.ts).
    id: "drafts",
    title: "In Progress",
    icon: "stories",
    description: "Everything in progress",
    group: "discover",
  },
  {
    id: "workspace",
    // v0.79.0 -- "Workspace & Project Studio". Sits right after
    // Dashboard, ahead of Explorer -- the domain layer everything
    // else now optionally lives inside (Workspace -> Project ->
    // Canon, v0.78.0 "Workspace Foundation") belongs at the top of
    // the rail, not buried among the content-authoring Studios it
    // sits above.
    title: "Workspace",
    icon: "world",
    description: "Workspaces & projects",
    group: "discover",
  },
  {
    id: "production",
    // v0.85.0 -- "Production Foundation". Sits right after Workspace,
    // ahead of Explorer -- the first step of what the release's own
    // roadmap calls a longer-term shift from an entity-centric Studio
    // to a production-centric one ("I'm making Book 3," not "I'm
    // editing fourteen Canon entities"). This release only adds
    // visibility (a Production references, never owns, the Story/
    // Artwork/Voice/Animation Canon underneath it); it does not yet
    // replace the entity-first navigation everything below it still
    // uses.
    title: "Production",
    icon: "production",
    description: "Production Studio",
    group: "operations",
  },
  {
    id: "diagnostics",
    // v1.10.0 -- "Universe Dashboard Experience Redesign". Sits right
    // after Production, ahead of Explorer: the technical-findings
    // home the redesigned Dashboard's "Review" links deep-link into
    // (spec section 13, "Diagnostics Separation") -- validation,
    // compiler, disconnected entities, relationship/educational
    // issues -- everything the *old* Dashboard used to render inline
    // as repeated warning cards now lives here instead, one level
    // away from the creator's home screen, not gone.
    title: "Diagnostics",
    icon: "search",
    description: "Universe Diagnostics",
    group: "operations",
  },
  {
    id: "explorer",
    title: "Explorer",
    icon: "explorer",
    description: "Universe Explorer",
    group: "discover",
  },
  {
    id: "characters",
    title: "Hero Forge",
    icon: "characters",
    description: "Meet the legends",
    group: "create",
  },
  {
    id: "stories",
    title: "Story Forge",
    icon: "stories",
    description: "The Observatory",
    group: "create",
  },
  {
    id: "scene-planning",
    // v1.6.0 -- "Scene Planning Foundation". Sits right after Stories,
    // ahead of Worlds -- the release's own framing is a pivot "from
    // asset production to story production": a ScenePlan orchestrates
    // an already-authored Story's Scenes into an ordered, governed
    // Story Timeline, so it belongs immediately next to the Story
    // Forge whose output it plans, upstream of every Bible/asset
    // Studio (Artwork Style, Character Appearance, Composition,
    // Quality) that a scene's own generation later reads from.
    title: "Scene Planning",
    icon: "production",
    description: "Story timelines",
    group: "create",
  },
  {
    id: "world",
    // v0.68.0 -- relabeled "World" -> "Worlds" (creative-discipline
    // nav language pass). `id` stays "world" -- it's a routing key
    // referenced elsewhere (StudioApplication.tsx's `case "World":`
    // switch, StudioContext.tsx), only the display label changes.
    title: "World Forge",
    icon: "world",
    description: "Cartography & galaxies",
    group: "create",
  },
  {
    id: "canon",
    title: "Canon Studio",
    icon: "canon",
    description: "The law of the universe",
    group: "universe",
  },
  {
    id: "relationships",
    title: "Canon Graph",
    icon: "relationships",
    description: "How everything connects",
    group: "universe",
  },
  {
    id: "artwork",
    // v0.68.0 -- relabeled "Artwork" -> "Art" (creative-discipline
    // nav language pass). v0.98.1 -- reverted per product feedback
    // ("Everything else uses domain terminology. 'Art' feels
    // informal.") -- back to "Artwork". v7.10.0 -- "The Art
    // Department". Renamed again, this time deliberately: product
    // feedback's own words, "You don't have Character Studio / Book
    // Studio / ... You have Numeria Studios. Inside Numeria Studios
    // are departments." This is the flagship department -- proof of
    // concept for that vision, not a repeat of the v0.68.0 "Art"
    // flip (a bare discipline name the user called "informal"). "Art
    // Department" reads as a place with a team, matching the
    // production-company framing without dropping the earlier
    // "Everything else uses domain terminology" lesson: the fuller
    // "Art Department" avoids the bare-word informality that reason
    // objected to. `id` stays "artwork" -- a routing key used
    // elsewhere unchanged either way.
    title: "Art Department",
    icon: "artwork",
    description: "Where illustrations come to life",
    group: "produce",
  },
  {
    id: "artwork-style",
    // v1.1.0 -- "Artwork Style Bible Foundation". Sits right after
    // Artwork, ahead of Books: the governed visual-language layer
    // every artwork provider now reads from before Artwork Studio's
    // ArtworkAuthoringPanel ever calls a provider -- belongs next to
    // the release it governs, upstream of the pipeline that consumes
    // it.
    title: "Artwork Style",
    icon: "artwork",
    description: "The style bible",
    group: "produce",
  },
  {
    id: "character-appearance",
    // v1.2.0 -- "Character Appearance Bible". Sits right after
    // Artwork Style: the per-Character governed visual identity that
    // feeds build_portrait_prompt() alongside a resolved Style Bible
    // -- belongs next to the release it governs, same reasoning
    // Artwork Style's own placement comment gives.
    title: "Character Appearance",
    icon: "artwork",
    description: "Appearance bibles",
    group: "produce",
  },
  {
    id: "composition-bible",
    // v1.3.0 -- "Composition Bible Foundation". Sits right after
    // Character Appearance: the third governed artwork-prompt
    // ingredient (how a scene is framed/balanced), alongside Style
    // Bible (how the universe looks) and Character Appearance (how a
    // character looks) -- belongs next to the releases it governs
    // alongside, same reasoning their own placement comments give.
    title: "Composition",
    icon: "artwork",
    description: "Framing the scene",
    group: "produce",
  },
  {
    id: "quality-profile",
    // v1.4.0 -- "Artwork Quality Gate Foundation". Sits right after
    // Composition, closing out the "governed artwork-prompt
    // ingredient" run (Style/Appearance/Composition) with the one
    // Bible-shaped record that is deliberately NOT a prompt
    // ingredient: the production contract every generated Artwork
    // Take is checked against after generation, not folded into the
    // prompt before it. Belongs next to the releases it verifies,
    // same reasoning their own placement comments give -- "teach
    // Numeria how to verify what it generated," immediately following
    // "teach Numeria what to generate."
    title: "Quality",
    icon: "artwork",
    description: "The artwork quality gate",
    group: "produce",
  },
  {
    id: "books",
    // v0.71.0 -- "Book Studio". Sits right before Compiler in the
    // rail, the same "one step before the pipeline that consumes it"
    // ordering Art already has relative to Compiler -- Book Studio
    // composes and previews a book from already-governed Canon
    // entities, then hands off to the same compiler Compiler Studio
    // exposes for everything else.
    title: "Book Studio",
    icon: "books",
    description: "The publishing house",
    group: "produce",
  },
  {
    id: "reel",
    // v0.72.0 -- "Story Visualization". Sits right after Books: it
    // visualizes a Book's already-composed pages (Timeline/Graph/
    // Play modes over the same page/scene resolution Book Studio
    // already computes), so it belongs next to the release it reads
    // from, still ahead of Compiler in the "author -> visualize ->
    // compile" ordering this rail has followed since Art/Books.
    title: "Story Reel",
    icon: "play",
    description: "The screening room",
    group: "produce",
  },
  {
    id: "animation",
    // v0.84.0 -- "Animation Studio Foundation". Sits right after Reel:
    // it directs an already-compiled Reel's camera/transitions/
    // captions/music/title cards, so it belongs next to the release
    // it reads from, still ahead of Compiler in the "author ->
    // visualize -> direct -> compile" ordering this rail has followed
    // since Art/Books/Reel.
    title: "Animation Studio",
    icon: "play",
    description: "The film studio",
    group: "produce",
  },
  {
    id: "generation",
    // v0.96.0 -- "Creative Generation Provider Framework". Sits right
    // before Compiler: a read-only view of which provider each
    // generation domain (artwork/voice/...) currently resolves to,
    // the operational layer immediately below the content-authoring
    // Studios above it and immediately above the pipeline (Compiler)
    // that consumes their output.
    title: "Generation",
    icon: "sparkle",
    description: "Generation Providers",
    group: "operations",
  },
  {
    id: "assets",
    // v0.98.0 -- "Production Asset Management Studio". Sits right
    // after Generation, still ahead of Compiler: v0.97.0 made a real
    // provider available; this release is the lifecycle-management
    // layer over what that provider (or the placeholder) actually
    // produces -- browse/inspect/compare/act on every ArtworkTake --
    // still upstream of the pipeline that consumes only the
    // *published* ones.
    title: "Assets",
    icon: "artwork",
    description: "Production Asset Management",
    group: "operations",
  },
  {
    id: "build",
    // v0.68.0 -- relabeled "Build" -> "Compiler" (creative-discipline
    // nav language pass, matching this section's own subtitle
    // "Compiler Studio"). `id` stays "build" -- a routing key used
    // elsewhere unchanged.
    title: "Compiler",
    icon: "build",
    description: "Compiler Studio",
    group: "operations",
  },
];

export function getStudio(
  id: StudioSection,
): StudioDefinition | undefined {
  return STUDIOS.find((studio) => studio.id === id);
}
