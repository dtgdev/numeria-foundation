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
    title: "World",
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
    title: "Artwork",
    icon: "artwork",
    description: "Artwork Studio",
  },
  {
    id: "build",
    title: "Build",
    icon: "build",
    description: "Compiler Studio",
  },
];

export function getStudio(
  id: StudioSection,
): StudioDefinition | undefined {
  return STUDIOS.find((studio) => studio.id === id);
}
