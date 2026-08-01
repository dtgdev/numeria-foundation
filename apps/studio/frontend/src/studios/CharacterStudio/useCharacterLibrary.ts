import { useEffect, useMemo, useState } from "react";

import type { CanonEntity, CanonRelationship } from "../../api";
import { getRelationships } from "../../api";

import { useStudio } from "../../hooks";

import {
  buildLibraryCardProfile,
  buildLibraryEntityIndex,
  type LibraryCardProfile,
  type LibraryEntityIndex,
} from "./characterProfile";

export interface CharacterLibrary {
  characters: CanonEntity[];
  entitiesById: Map<string, CanonEntity>;
  libraryIndex: LibraryEntityIndex;
  libraryProfiles: Map<string, LibraryCardProfile>;
}

/**
 * v2.6.1 -- "Cosmos as the Default Numeria Entry Point". Extracted
 * from `CharacterStudio.tsx` (unchanged logic, just lifted out of
 * that component so it has no dependency on Character Studio's own
 * mounted state) so `CosmosLandingRoute.tsx` can build the exact same
 * `characters`/`libraryProfiles`/`libraryIndex` `FocusCosmosShell`
 * needs, without depending on Character Studio, a selected hero, an
 * open project breadcrumb, or any other docked-Studio state -- Task
 * 3's "must not depend on... a previously mounted Canon Explorer...
 * hidden Studio DOM elements" requirement, made structurally true
 * rather than merely true by coincidence of what happens to render.
 *
 * `usesSceneRelationships` (USES_SCENE, Lesson -> Scene) keeps its
 * own original comment's reasoning unchanged: fetched once,
 * independent of which character is selected, the missing hop needed
 * to work out Lesson participation from a character's Scene
 * appearances. Both `CharacterStudio.tsx` and `CosmosLandingRoute.tsx`
 * now call this same hook, so the standalone Cosmos route's hero
 * inspector/readiness data can never quietly drift from the docked
 * Character Studio's own numbers.
 */
export function useCharacterLibrary(): CharacterLibrary {
  const { characters, entities } = useStudio();

  const [usesSceneRelationships, setUsesSceneRelationships] = useState<
    CanonRelationship[]
  >([]);

  useEffect(() => {
    let cancelled = false;

    getRelationships("USES_SCENE")
      .then((result) => {
        if (!cancelled) {
          setUsesSceneRelationships(result);
        }
      })
      .catch(() => {
        // Lesson participation degrades to "0 lessons" rather than
        // blocking the rest of the studio -- same "honest, not
        // fatal" pattern the rest of Studio uses for optional data.
      });

    return () => {
      cancelled = true;
    };
  }, []);

  const entitiesById = useMemo(() => {
    const map = new Map<string, CanonEntity>();

    for (const entity of entities) {
      map.set(entity.id, entity);
    }

    return map;
  }, [entities]);

  const libraryIndex = useMemo(
    () => buildLibraryEntityIndex(entities),
    [entities],
  );

  const libraryProfiles = useMemo(() => {
    const map = new Map<string, LibraryCardProfile>();

    for (const character of characters) {
      map.set(
        character.id,
        buildLibraryCardProfile(
          character,
          libraryIndex,
          usesSceneRelationships,
          entitiesById,
        ),
      );
    }

    return map;
  }, [characters, libraryIndex, usesSceneRelationships, entitiesById]);

  return { characters, entitiesById, libraryIndex, libraryProfiles };
}
