import type { IconName } from "../components/ui";

export type StudioSection =
  | "dashboard"
  | "explorer"
  | "characters"
  | "stories"
  | "world"
  | "canon"
  | "relationships"
  | "artwork"
  | "books"
  | "build";

export interface StudioDefinition {
  id: StudioSection;
  title: string;
  icon: IconName;
  description: string;
}

export const STUDIOS: StudioDefinition[] = [
  {
    id: "dashboard",
    title: "Dashboard",
    icon: "dashboard",
    description: "Universe Mission Control",
  },
  {
    id: "explorer",
    title: "Explorer",
    icon: "explorer",
    description: "Universe Explorer",
  },
  {
    id: "characters",
    title: "Characters",
    icon: "characters",
    description: "Hero Forge",
  },
  {
    id: "stories",
    title: "Stories",
    icon: "stories",
    description: "Story Forge",
  },
  {
    id: "world",
    // v0.68.0 -- relabeled "World" -> "Worlds" (creative-discipline
    // nav language pass). `id` stays "world" -- it's a routing key
    // referenced elsewhere (StudioApplication.tsx's `case "World":`
    // switch, StudioContext.tsx), only the display label changes.
    title: "Worlds",
    icon: "world",
    description: "World Forge",
  },
  {
    id: "canon",
    title: "Canon",
    icon: "canon",
    description: "Canon Studio",
  },
  {
    id: "relationships",
    title: "Relationships",
    icon: "relationships",
    description: "Canon Graph",
  },
  {
    id: "artwork",
    // v0.68.0 -- relabeled "Artwork" -> "Art" (creative-discipline
    // nav language pass). `id` stays "artwork" -- a routing key used
    // elsewhere unchanged.
    title: "Art",
    icon: "artwork",
    description: "Artwork Studio",
  },
  {
    id: "books",
    // v0.71.0 -- "Book Studio". Sits right before Compiler in the
    // rail, the same "one step before the pipeline that consumes it"
    // ordering Art already has relative to Compiler -- Book Studio
    // composes and previews a book from already-governed Canon
    // entities, then hands off to the same compiler Compiler Studio
    // exposes for everything else.
    title: "Books",
    icon: "books",
    description: "Book Studio",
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
  },
];

export function getStudio(
  id: StudioSection,
): StudioDefinition | undefined {
  return STUDIOS.find((studio) => studio.id === id);
}
