import { useCallback } from "react";

import { useStudio } from "../hooks";
import FocusCosmosShell from "../studios/CharacterStudio/components/FocusCosmosShell/FocusCosmosShell";
import { useCharacterLibrary } from "../studios/CharacterStudio/useCharacterLibrary";
import { navigate } from "./router";

import "./CosmosLandingRoute.css";

/**
 * v2.6.1 -- "Cosmos as the Default Numeria Entry Point". Mounted only
 * at `/` and `/universe` (see `router.ts`'s `resolveRoute`) -- never
 * alongside `StudioApplication`, so there is never a hidden Studio
 * page (or a second `FocusCosmosShell`) behind the standalone Cosmos.
 * Its own data (`characters`/`libraryProfiles`/`libraryIndex`) comes
 * from the same `useCharacterLibrary()` hook `CharacterStudio.tsx`
 * uses, and its loading/error states reuse `useStudio()`'s own
 * `loading`/`error`/`loadStudio` -- the same real Canon load Studio
 * itself waits on, not a second fetch.
 *
 * Task 3's "no character is preselected" is true by construction, not
 * by extra code here: `FocusCosmosShell`'s own `cosmosSelectedId`
 * always starts `null` as of v2.6.0, regardless of caller.
 */
export default function CosmosLandingRoute() {
  const { loading, error, loadStudio, selectEntity } = useStudio();
  const { characters, libraryProfiles, libraryIndex } = useCharacterLibrary();

  const enterStudio = useCallback(() => {
    navigate("/studio");
  }, []);

  // v2.6.1 -- Task 4 "Loading behavior": "keep the dark cosmos
  // background visible... do not show an empty white application
  // page... do not fabricate galaxies or characters." Canon data
  // (`characters`) isn't real yet at this point, so there is nothing
  // honest to render as a universe -- a plain dark loading state
  // (not a placeholder starfield built from nothing) is the honest
  // choice here, matching the same restraint the entrance sequence
  // itself already applies to never inventing content.
  if (loading) {
    return (
      <div className="cosmos-landing-state" role="status">
        <p className="cosmos-landing-mark">Numeria</p>
        <p className="cosmos-landing-message">
          Mapping the mathematical universe&hellip;
        </p>
      </div>
    );
  }

  // v2.6.1 -- Task 4 "Error behavior": exact copy from the PRD's own
  // example. "Do not silently fall back to Canon Explorer" -- Retry
  // re-runs the same `loadStudio()` Studio's own error state already
  // calls, and Enter Studio is a real, honest way out rather than a
  // dead end if the retry keeps failing too.
  if (error) {
    return (
      <div className="cosmos-landing-state cosmos-landing-state-error" role="alert">
        <p className="cosmos-landing-mark">Numeria</p>
        <p className="cosmos-landing-message">
          The Numeria universe could not be loaded.
        </p>
        <div className="cosmos-landing-actions">
          <button type="button" onClick={() => void loadStudio()}>
            Retry
          </button>
          <button type="button" onClick={enterStudio}>
            Enter Studio
          </button>
        </div>
      </div>
    );
  }

  return (
    <FocusCosmosShell
      entryMode="standalone"
      characters={characters}
      libraryProfiles={libraryProfiles}
      libraryIndex={libraryIndex}
      onExit={enterStudio}
      onOpenHeroStudio={(characterId) => {
        // v2.6.1 -- Task 2/3: lands on the real Hero Forge with the
        // right hero already selected -- the same `selectEntity()`
        // primitive `StudioApplication.tsx`'s own `onOpenEntity`
        // switch already uses for identical "open this entity's
        // Studio" actions elsewhere in the app. Deep-linking straight
        // into a specific sub-tab (Overview vs Artwork vs
        // Relationships) would need the same URL query-param
        // infrastructure this app has never had (see router.ts's own
        // docstring) -- out of scope this release, see docs
        // "Declined."
        selectEntity(characterId);
        navigate("/characters");
      }}
      onArtwork={(characterId) => {
        selectEntity(characterId);
        navigate("/characters");
      }}
      onRelationships={(characterId) => {
        selectEntity(characterId);
        navigate("/characters");
      }}
    />
  );
}
