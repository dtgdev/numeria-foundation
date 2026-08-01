import type { CanonEntity } from "../../../../api";

import { Button, Icon } from "../../../../components/ui";
import { getEntityAccent } from "../../../../theme/characterAccent";

import { readText, type LibraryCardProfile } from "../../characterProfile";
import { resolveUniverseIdentity } from "../../universeProfile";

import "./UniverseHeroInspector.css";

interface UniverseHeroInspectorProps {
  character: CanonEntity | null;
  profile: LibraryCardProfile | null;
  onOpenStudio: () => void;
  onArtwork: () => void;
  onRelationships: () => void;
  onMore: () => void;
  /** v2.3.0 -- "the inspector still feels too much like a webpage...
   * lighter, more minimal." Cosmos-only: hides the readiness block
   * and the Artwork/Relationships/More secondary row, leaving just
   * portrait, name, meta, quote, and one primary action --
   * "everything else lives inside Hero Studio." The docked Universe
   * View inside CharacterStudio.tsx never passes this, so its
   * verified v2.1.1 layout is unaffected. */
  minimal?: boolean;
  /** v2.5.0 -- "Holographic Character Manifestation" trims the hover
   * apparition down to one action, so these two -- previously only
   * reachable from that transient card -- surface here instead, on
   * the persistent selected-hero inspector. Optional and additive:
   * the docked (non-minimal) Universe View never passes them, so its
   * existing Artwork/Relationships/More row is unaffected. */
  onHearVoice?: () => void;
  onTraceConnections?: () => void;
}

/**
 * v2.1.1 -- "The Elegant Universe Refinement". The Hero Command Deck's
 * replacement inside Universe View: "Convert Hero Command Deck into a
 * contextual right-side inspector appearing after star selection...
 * must fit ~one screen height." Deliberately small -- portrait/symbol,
 * name, symbol, role, one-sentence identity, readiness summary, one
 * primary action, up to 3 compact metadata rows, and compact secondary
 * links. Everything else (the full 14-dimension readiness list, long
 * Character Intelligence cards, tabs) stays exclusively in the real
 * Character Studio (`libraryView === "studio"`), reached only through
 * "Open Hero Studio" -- this component never renders any of that
 * itself, by design, not by omission.
 *
 * No new data: every field here is read from the same `profile`
 * (`LibraryCardProfile` -- the Library grid's own per-card assembly)
 * and `resolveUniverseIdentity()` the starfield itself already uses,
 * so the inspector can never show something the universe doesn't
 * agree with.
 */
export default function UniverseHeroInspector({
  character,
  profile,
  onOpenStudio,
  onArtwork,
  onRelationships,
  onMore,
  minimal = false,
  onHearVoice,
  onTraceConnections,
}: UniverseHeroInspectorProps) {
  if (!character || !profile) {
    // v2.1.1 -- "Default (no selection) state: quiet intro." In the
    // real roster today `selectedCharacter` always defaults to the
    // first character (a shared default this pass declines to change
    // -- see the release notes), so in practice this only renders for
    // a genuinely empty roster. Implemented correctly anyway, honestly,
    // rather than skipped as unreachable.
    return (
      <div className="universe-hero-inspector universe-hero-inspector--empty">
        <p className="universe-hero-inspector-empty-title">Select a star</p>
        <p className="universe-hero-inspector-empty-body">
          Explore the mathematical heroes of Numeria. Each light represents a
          character, concept, and story.
        </p>
      </div>
    );
  }

  const identity = resolveUniverseIdentity(character);
  const role = readText(character, "role", "Canon Hero");
  const oneLiner = readText(
    character,
    "signature_quote",
    "Every mathematical idea holds a story waiting to be discovered.",
  );
  const accent = getEntityAccent(character);
  const portraitUrl =
    profile.portrait.status === "published" ? profile.portrait.imageUrl : null;

  return (
    <div className="universe-hero-inspector">
      <div className="universe-hero-inspector-portrait" style={{ ["--accent" as string]: accent }}>
        {portraitUrl ? (
          <img src={portraitUrl} alt={character.name} />
        ) : (
          <div className="universe-hero-inspector-placeholder">
            <span className="universe-hero-inspector-placeholder-symbol">
              {identity.symbol}
            </span>
            <span className="universe-hero-inspector-placeholder-label">
              Portrait not yet published
            </span>
          </div>
        )}
      </div>

      <div className="universe-hero-inspector-identity">
        <h3 className="universe-hero-inspector-name">{character.name}</h3>
        <p className="universe-hero-inspector-meta">
          {identity.symbol} · {role}
        </p>
        <blockquote className="universe-hero-inspector-quote">
          &ldquo;{oneLiner}&rdquo;
        </blockquote>
      </div>

      {!minimal ? (
        <div className="universe-hero-inspector-readiness">
          <span className="universe-hero-inspector-readiness-count">
            {profile.readiness.authoredCount} of {profile.readiness.totalCount}{" "}
            ready
          </span>
          {profile.readiness.nextAction && (
            <span className="universe-hero-inspector-next-action">
              {profile.readiness.nextAction.label}
            </span>
          )}
        </div>
      ) : null}

      <Button onClick={onOpenStudio} className="universe-hero-inspector-primary">
        <Icon name="canon" size={15} />
        {minimal ? "Meet" : "Open Hero Studio"}
      </Button>

      {!minimal ? (
        <div className="universe-hero-inspector-secondary">
          <button type="button" onClick={onArtwork}>
            Artwork
          </button>
          <button type="button" onClick={onRelationships}>
            Relationships
          </button>
          <button type="button" onClick={onMore}>
            More
          </button>
        </div>
      ) : null}

      {minimal && (onHearVoice || onTraceConnections) ? (
        <div className="universe-hero-inspector-cosmos-actions">
          {onHearVoice ? (
            <button type="button" onClick={onHearVoice}>
              <span aria-hidden="true">&#128266;</span> Hear Voice
            </button>
          ) : null}
          {onTraceConnections ? (
            <button type="button" onClick={onTraceConnections}>
              Reveal Constellation
            </button>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
