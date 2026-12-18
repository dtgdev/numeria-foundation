import type { IconName } from "../components/ui";

import { STUDIOS, type StudioSection } from "./StudioRegistry";

/**
 * Studio Navigation Consolidation (requirements revision 2, signed off
 * 2026-12-15). The main rail shows exactly five task-shaped spaces
 * instead of one entry per Studio. This file is the single typed map
 * from every `StudioSection` to its ONE canonical place: a space, an
 * area within it (main or Settings) and a task-word label.
 *
 * Navigation only: no section id, route, screen or data changes. The
 * Front Door (`/`), Cosmos (`/universe`) and the Task Workspace
 * (`/task/<section>`) are routes outside the rail and are not spaces.
 */

export type StudioSpace =
  | "home"
  | "story"
  | "characters-world"
  | "production"
  | "library";

export interface SpaceDefinition {
  id: StudioSpace;
  title: string;
  description: string;
  icon: IconName;
  /** The section a click on the space opens. Must live in this space. */
  defaultSection: StudioSection;
  /** Library sits apart from the four creative spaces, visually secondary. */
  secondary?: boolean;
}

export const SPACES: readonly SpaceDefinition[] = [
  {
    id: "home",
    title: "Home",
    description: "Continue creating",
    icon: "production",
    defaultSection: "production-center",
  },
  {
    id: "story",
    title: "Story",
    description: "Stories, scenes and books",
    icon: "stories",
    defaultSection: "stories",
  },
  {
    id: "characters-world",
    title: "Characters & World",
    description: "Heroes, looks and places",
    icon: "characters",
    defaultSection: "characters",
  },
  {
    id: "production",
    title: "Production",
    description: "Art, animation and reels",
    icon: "artwork",
    defaultSection: "artwork",
  },
  {
    id: "library",
    title: "Library",
    description: "Canon, graph and tools",
    icon: "canon",
    defaultSection: "canon",
    secondary: true,
  },
];

export type SpaceArea = "main" | "settings";

export interface SectionPlacement {
  space: StudioSpace;
  area: SpaceArea;
  /** Task words shown in the space's sub-navigation. */
  label: string;
  /** Order within the space's area. */
  order: number;
}

/**
 * One canonical location per section. `Record<StudioSection, ...>`
 * makes the map exhaustive at compile time: adding a section to
 * `StudioSection` without placing it here fails `tsc`. Object keys
 * also make a second mapping impossible.
 */
export const SECTION_PLACEMENT: Record<StudioSection, SectionPlacement> = {
  "production-center": { space: "home", area: "main", label: "Continue Creating", order: 1 },
  dashboard: { space: "home", area: "main", label: "Mission Control", order: 2 },
  // Studio Draft Lane D4: unfinished Canon records are "In Progress";
  // "Drafts" now means unsaved work (shown on Continue Creating).
  drafts: { space: "home", area: "main", label: "In Progress", order: 3 },

  stories: { space: "story", area: "main", label: "Stories", order: 1 },
  "scene-planning": { space: "story", area: "main", label: "Scene Planning", order: 2 },
  books: { space: "story", area: "main", label: "Books", order: 3 },

  characters: { space: "characters-world", area: "main", label: "Characters", order: 1 },
  "character-appearance": { space: "characters-world", area: "main", label: "Appearance", order: 2 },
  world: { space: "characters-world", area: "main", label: "World", order: 3 },

  artwork: { space: "production", area: "main", label: "Art", order: 1 },
  production: { space: "production", area: "main", label: "Productions", order: 2 },
  animation: { space: "production", area: "main", label: "Animation", order: 3 },
  reel: { space: "production", area: "main", label: "Story Reel", order: 4 },
  assets: { space: "production", area: "main", label: "Assets", order: 5 },
  "artwork-style": { space: "production", area: "settings", label: "Style", order: 1 },
  "composition-bible": { space: "production", area: "settings", label: "Composition", order: 2 },
  "quality-profile": { space: "production", area: "settings", label: "Quality", order: 3 },
  generation: { space: "production", area: "settings", label: "Providers", order: 4 },

  canon: { space: "library", area: "main", label: "Canon", order: 1 },
  relationships: { space: "library", area: "main", label: "Canon Graph", order: 2 },
  explorer: { space: "library", area: "main", label: "Explorer", order: 3 },
  diagnostics: { space: "library", area: "main", label: "Diagnostics", order: 4 },
  build: { space: "library", area: "main", label: "Compiler", order: 5 },
  workspace: { space: "library", area: "settings", label: "Workspaces", order: 1 },
};

export interface CrossLink {
  /** The space whose sub-navigation shows the link. */
  space: StudioSpace;
  /** Where it goes: always the target's canonical location. */
  target: StudioSection;
  label: string;
}

/** Convenience links, never a second mapping: opening one marks the
 * target's canonical space as current. */
export const CROSS_LINKS: readonly CrossLink[] = [
  { space: "production", target: "character-appearance", label: "Appearance" },
];

export function getSpace(id: StudioSpace): SpaceDefinition {
  const space = SPACES.find((entry) => entry.id === id);
  if (!space) {
    throw new Error(`Unknown studio space: ${id}`);
  }
  return space;
}

/** The canonical space of a section. */
export function spaceOf(section: StudioSection): SpaceDefinition {
  return getSpace(SECTION_PLACEMENT[section].space);
}

export interface SpaceItem {
  section: StudioSection;
  label: string;
}

/** A space's sections in one area, in display order. */
export function sectionsIn(space: StudioSpace, area: SpaceArea): SpaceItem[] {
  return (Object.entries(SECTION_PLACEMENT) as [StudioSection, SectionPlacement][])
    .filter(([, placement]) => placement.space === space && placement.area === area)
    .sort(([, a], [, b]) => a.order - b.order)
    .map(([section, placement]) => ({ section, label: placement.label }));
}

export function crossLinksIn(space: StudioSpace): readonly CrossLink[] {
  return CROSS_LINKS.filter((link) => link.space === space);
}

/**
 * Runtime consistency checks the type system can't express. Returns
 * readable problems; an empty list means the map is valid. Run by
 * the navigation tests.
 */
export function validateSpaceMap(): string[] {
  const problems: string[] = [];
  const placed = new Set(Object.keys(SECTION_PLACEMENT));
  const registered = new Set(STUDIOS.map((studio) => studio.id));

  for (const id of registered) {
    if (!placed.has(id)) problems.push(`Section "${id}" has no space.`);
  }
  for (const id of placed) {
    if (!registered.has(id as StudioSection)) {
      problems.push(`Section "${id}" is placed but not registered.`);
    }
  }
  if (SPACES.length !== 5) {
    problems.push(`The rail must have exactly 5 spaces, not ${SPACES.length}.`);
  }
  const spaceIds = new Set(SPACES.map((space) => space.id));
  if (spaceIds.size !== SPACES.length) problems.push("A space id is used twice.");

  for (const space of SPACES) {
    if (SECTION_PLACEMENT[space.defaultSection]?.space !== space.id) {
      problems.push(`Space "${space.id}" opens "${space.defaultSection}", which lives elsewhere.`);
    }
    for (const area of ["main", "settings"] as const) {
      const orders = sectionsIn(space.id, area).map(
        (item) => SECTION_PLACEMENT[item.section].order,
      );
      if (new Set(orders).size !== orders.length) {
        problems.push(`Space "${space.id}" (${area}) repeats an order number.`);
      }
    }
    if (sectionsIn(space.id, "main").length === 0) {
      problems.push(`Space "${space.id}" has no main sections.`);
    }
  }
  for (const [id, placement] of Object.entries(SECTION_PLACEMENT)) {
    if (!spaceIds.has(placement.space)) {
      problems.push(`Section "${id}" points to unknown space "${placement.space}".`);
    }
  }
  for (const link of CROSS_LINKS) {
    if (!SECTION_PLACEMENT[link.target]) {
      problems.push(`Cross-link to unknown section "${link.target}".`);
    } else if (SECTION_PLACEMENT[link.target].space === link.space) {
      problems.push(`Cross-link to "${link.target}" points into its own space; use its canonical item.`);
    }
  }
  return problems;
}
