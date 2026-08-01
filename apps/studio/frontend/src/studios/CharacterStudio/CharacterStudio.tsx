import { useEffect, useMemo, useState } from "react";
import type { CSSProperties } from "react";

import type { CanonEntity, CanonRelationship } from "../../api";
import { getRelationships } from "../../api";

import RelationshipGraph from "../../components/RelationshipGraph";

import { Badge, Button, Card, GeometricAvatar, Icon } from "../../components/ui";

import { useStudio } from "../../hooks";

import { getEntityAccent } from "../../theme/characterAccent";

import type { NumeriaEntity } from "../../engine";

import { HeroBanner } from "./components/HeroBanner";
import { VoiceAuthoringPanel } from "../../components/authoring/VoiceAuthoringPanel";

import {
  computeAnimationCompleteness,
  computeCompleteness,
  computePowerSummary,
  getCharacterArtworks,
  getCharacterBonds,
  getCharacterStoryBeats,
  getCharacterVoiceLines,
  getLessonAppearances,
  getPrimaryBook,
  getStoryAppearances,
  readStringList,
  readText,
  readVoiceProfile,
  resolvePortraitArtwork,
  resolvePrimaryVoiceLine,
} from "./characterProfile";

import "./CharacterStudio.css";

interface CharacterStudioProps {
  onCreateCharacter: () => void;
  onAddRelationship: () => void;
  onOpenEntity?: (entity: NumeriaEntity) => void;
}

function toNumeriaEntity(entity: CanonEntity): NumeriaEntity {
  return {
    id: entity.id,
    type: entity.type,
    name: entity.name,
    path: "",
    data: {},
  };
}

export default function CharacterStudio({
  onCreateCharacter,
  onAddRelationship,
  onOpenEntity,
}: CharacterStudioProps) {
  const {
    characters,
    entities,
    neighborData,
    neighborsError,
    neighborsLoading,
    selectedEntity,
    selectedId,
    selectEntity,
    refreshStudio,
    refreshNeighbors,
  } = useStudio();

  // v0.65.0 -- "Canon Authoring Studio". Off by default -- Character
  // Studio's own reading experience (Hero, completeness, bonds, ...)
  // stays the default view; authoring is an opt-in panel a visitor
  // reaches deliberately, not something that reflows the page for
  // everyone browsing read-only.
  const [showVoiceAuthoring, setShowVoiceAuthoring] = useState(false);

  const selectedCharacter =
    selectedEntity?.type === "Character"
      ? selectedEntity
      : characters.find((character) => character.id === selectedId) ??
        characters[0] ??
        null;

  // USES_SCENE (Lesson -> Scene) is fetched once, independent of which
  // character is selected -- there are only a handful in the whole
  // Canon (4 as of v0.51.0), and it's the missing hop needed to work
  // out Lesson participation from a character's own Scene appearances
  // (FEATURES_CHARACTER, 1-hop, already covered by `neighborData`).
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

  const completeness = useMemo(
    () =>
      selectedCharacter
        ? computeCompleteness(selectedCharacter)
        : null,
    [selectedCharacter],
  );

  const powerSummary = useMemo(
    () =>
      selectedCharacter
        ? computePowerSummary(selectedCharacter)
        : null,
    [selectedCharacter],
  );

  const animationCompleteness = useMemo(
    () =>
      selectedCharacter
        ? computeAnimationCompleteness(selectedCharacter)
        : null,
    [selectedCharacter],
  );

  const bonds = useMemo(() => {
    if (!selectedCharacter) {
      return [];
    }

    return getCharacterBonds(selectedCharacter)
      .map((bond) => ({
        ...bond,
        character: entitiesById.get(bond.characterId) ?? null,
      }))
      .filter(
        (bond): bond is typeof bond & { character: CanonEntity } =>
          bond.character !== null,
      );
  }, [selectedCharacter, entitiesById]);

  const storyAppearances = useMemo(() => {
    if (!selectedCharacter || !neighborData) {
      return [];
    }

    return getStoryAppearances(
      selectedCharacter.id,
      neighborData.relationships,
      neighborData.neighbors,
    );
  }, [selectedCharacter, neighborData]);

  const primaryBook = useMemo(
    () => getPrimaryBook(storyAppearances),
    [storyAppearances],
  );

  // v1.24.0 -- "Hero Command Deck" / Story Beat Timeline. Real, per-
  // Scene `narrative_beat`s (the same 8-beat vocabulary Story
  // Studio's own Timeline and Animation Studio's Director's
  // Assistant already read), reused here rather than re-derived.
  // See `getCharacterStoryBeats()` in characterProfile.ts.
  const storyBeats = useMemo(
    () => getCharacterStoryBeats(storyAppearances),
    [storyAppearances],
  );

  const lessonAppearances = useMemo(
    () =>
      getLessonAppearances(
        storyAppearances,
        usesSceneRelationships,
        entitiesById,
      ),
    [storyAppearances, usesSceneRelationships, entitiesById],
  );

  // v0.52.0 -- "Artwork Pipeline Foundation": HAS_ARTWORK (Character ->
  // Artwork, outgoing) is 1-hop from the character, same as
  // FEATURES_CHARACTER is for Story Participation above -- resolvable
  // entirely from the character's own `neighborData`, no extra fetch.
  const artworks = useMemo(() => {
    if (!selectedCharacter || !neighborData) {
      return [];
    }

    return getCharacterArtworks(
      selectedCharacter.id,
      neighborData.relationships,
      neighborData.neighbors,
    );
  }, [selectedCharacter, neighborData]);

  const portraitArtwork = useMemo(
    () => resolvePortraitArtwork(artworks),
    [artworks],
  );

  // v0.61.0 -- "Character Voice Canon": HAS_VOICE_LINE (Character ->
  // VoiceLine, outgoing) is the same 1-hop shape as HAS_ARTWORK above,
  // resolvable from the character's own `neighborData`. `voiceProfile`
  // (the `voice:` block) is a plain field read, no relationship hop
  // needed at all.
  const voiceProfile = useMemo(
    () => (selectedCharacter ? readVoiceProfile(selectedCharacter) : null),
    [selectedCharacter],
  );

  const voiceLines = useMemo(() => {
    if (!selectedCharacter || !neighborData) {
      return [];
    }

    return getCharacterVoiceLines(
      selectedCharacter.id,
      neighborData.relationships,
      neighborData.neighbors,
    );
  }, [selectedCharacter, neighborData]);

  const primaryVoiceLine = useMemo(
    () => resolvePrimaryVoiceLine(voiceLines),
    [voiceLines],
  );

  // v0.62.0 -- "Living Galaxy". A monotonically increasing counter,
  // bumped every time the Hero's "Hear {name}" control fires -- the
  // Relationship Galaxy watches it and plays a single ripple from
  // its center node in response. Reset on character switch so a
  // pulse from the *previous* hero never replays against the newly
  // selected one (the center node's own key changes on switch, so
  // without this reset a stale nonzero signal would immediately
  // retrigger the ripple on the freshly mounted node).
  const [voicePulseSignal, setVoicePulseSignal] = useState(0);

  useEffect(() => {
    setVoicePulseSignal(0);
  }, [selectedCharacter?.id]);

  function handleVoiceLineTriggered() {
    setVoicePulseSignal((previous) => previous + 1);
  }

  // v0.62.2 -- "Living Galaxy" shipped click-to-switch-hero with no
  // way back: a user who clicked a neighbor node into a character
  // with zero relationships of their own had no path back to where
  // they started short of re-finding them in the casting grid. A
  // small back-stack, pushed to only when navigation happens *via
  // the galaxy* -- picking a character from the casting grid directly
  // is a deliberate fresh start and clears it, the same distinction a
  // browser's own back button makes between following a link and
  // typing a new URL.
  const [galaxyHistory, setGalaxyHistory] = useState<string[]>([]);

  function handleGalaxyNavigate(entityId: string) {
    if (selectedCharacter && selectedCharacter.id !== entityId) {
      setGalaxyHistory((previous) => [...previous, selectedCharacter.id]);
    }

    selectEntity(entityId);
  }

  function handleGalaxyBack() {
    setGalaxyHistory((previous) => {
      if (previous.length === 0) {
        return previous;
      }

      const next = previous.slice(0, -1);
      selectEntity(previous[previous.length - 1]);
      return next;
    });
  }

  const previousCharacterName =
    galaxyHistory.length > 0
      ? entitiesById.get(galaxyHistory[galaxyHistory.length - 1])?.name ??
        null
      : null;

  function openRef(entity: CanonEntity) {
    onOpenEntity?.(toNumeriaEntity(entity));
  }

  function RefChip({ entity }: { entity: CanonEntity }) {
    return (
      <button
        type="button"
        className="character-ref-chip"
        onClick={() => openRef(entity)}
        disabled={!onOpenEntity}
        title={onOpenEntity ? `Open ${entity.name}` : entity.name}
      >
        {entity.name}
      </button>
    );
  }

  return (
    <div className="character-studio">
      <section className="character-library-casting">
        <header className="character-library-casting-header">
          <div>
            <p className="character-studio-eyebrow">HERO FORGE</p>

            <h2>Character Library</h2>

            <p>Explore and forge the heroes of Numeria.</p>
          </div>

          <Button onClick={onCreateCharacter}>
            <Icon name="sparkle" size={15} />
            Forge Hero
          </Button>
        </header>

        {/* v0.58 -- "casting room" redesign: a wide 3-column grid of
         * large-portrait cards instead of a cramped, narrow list --
         * the library is meant to be exciting to browse, not just a
         * lookup table. Portraits fall back to the same silhouette
         * treatment as the Hero banner (no real character has an
         * approved portrait image yet, so this is the honest normal
         * state, not a degraded one). */}
        <div className="character-library-grid">
          {characters.map((character) => {
            const selected = selectedCharacter?.id === character.id;
            const charCompleteness = computeCompleteness(character);
            const charAccent = getEntityAccent(character);

            return (
              <button
                key={character.id}
                type="button"
                className={[
                  "character-casting-card",
                  selected ? "selected" : "",
                ]
                  .filter(Boolean)
                  .join(" ")}
                style={
                  { "--character-accent": charAccent } as CSSProperties
                }
                onClick={() => {
                  setGalaxyHistory([]);
                  selectEntity(character.id);
                }}
              >
                <span className="character-casting-portrait">
                  <GeometricAvatar size={68} accent={charAccent} />
                </span>

                <span className="character-casting-body">
                  <strong>{character.name}</strong>

                  <span className="character-casting-badges">
                    <Badge tone={selected ? "brand" : "neutral"}>
                      {readText(character, "role", "Canon Hero")}
                    </Badge>

                    <Badge
                      tone={
                        charCompleteness.authoredCount ===
                        charCompleteness.totalCount
                          ? "success"
                          : charCompleteness.authoredCount === 0
                            ? "danger"
                            : "warning"
                      }
                    >
                      {charCompleteness.authoredCount}/
                      {charCompleteness.totalCount}
                    </Badge>
                  </span>
                </span>
              </button>
            );
          })}
        </div>
      </section>

      <main className="character-studio-canvas">
        {selectedCharacter &&
        completeness &&
        powerSummary &&
        animationCompleteness ? (
          <>
            <HeroBanner
              key={selectedCharacter.id}
              character={selectedCharacter}
              completeness={completeness}
              powerSummary={powerSummary}
              canonRelationshipCount={
                neighborData?.relationships.length ?? 0
              }
              storyCount={storyAppearances.length}
              lessonCount={lessonAppearances.length}
              artworkCount={artworks.length}
              animationCompleteness={animationCompleteness}
              primaryBook={primaryBook}
              portraitArtwork={portraitArtwork}
              voiceProfile={voiceProfile}
              primaryVoiceLine={primaryVoiceLine}
              onAddRelationship={onAddRelationship}
              onForgeHero={onCreateCharacter}
              onVoiceLineTriggered={handleVoiceLineTriggered}
            />

            <Card
              title="Profile Completeness"
              description="Which of this hero's profile fields are authored in the Canon, checked directly against the real data (not assumed)."
            >
              <ul className="character-completeness-list">
                {completeness.fields.map((field) => (
                  <li
                    key={field.key}
                    className={
                      field.present
                        ? "character-completeness-present"
                        : "character-completeness-missing"
                    }
                  >
                    <span aria-hidden="true">
                      {field.present ? "✓" : "○"}
                    </span>
                    {field.label}
                  </li>
                ))}
              </ul>
            </Card>

            <Card
              title="Author Voice"
              description="Edit this hero's voice identity, author VoiceLines, and generate/review/approve/publish audio takes -- v0.65.0's Canon Authoring Studio."
              action={
                <Button
                  variant="secondary"
                  onClick={() => setShowVoiceAuthoring((value) => !value)}
                >
                  {showVoiceAuthoring ? "Hide" : "Open"}
                </Button>
              }
            >
              {!showVoiceAuthoring && (
                <p>
                  {voiceLines.length} voice line
                  {voiceLines.length === 1 ? "" : "s"} authored for{" "}
                  {selectedCharacter.name}.
                </p>
              )}
            </Card>

            {showVoiceAuthoring && (
              <VoiceAuthoringPanel
                key={selectedCharacter.id}
                character={selectedCharacter}
                voiceLines={voiceLines.map((line) => line.entity)}
                onChanged={() => {
                  void refreshStudio();
                  void refreshNeighbors(selectedCharacter.id);
                }}
              />
            )}

            <section className="character-detail-grid">
              <Card
                id="character-power"
                title="Mathematical Power"
                description="The mathematical ability this hero embodies."
                emphasis="featured"
              >
                {powerSummary.hasContent ? (
                  <>
                    <p>{powerSummary.headline}</p>

                    {powerSummary.abilities.length > 0 && (
                      <ul className="character-ability-list">
                        {powerSummary.abilities.map((ability) => (
                          <li key={ability}>{ability}</li>
                        ))}
                      </ul>
                    )}
                  </>
                ) : (
                  <p>{powerSummary.headline}</p>
                )}
              </Card>

              <Card
                title="Educational Mission"
                description="What learners should understand after meeting this hero."
              >
                <p>
                  {readText(
                    selectedCharacter,
                    "educational_mission",
                    readText(
                      selectedCharacter,
                      "educationalMission",
                      "No educational mission has been documented yet.",
                    ),
                  )}
                </p>

                {readStringList(selectedCharacter, "teaching_objectives")
                  .length > 0 && (
                  <ul className="character-ability-list">
                    {readStringList(
                      selectedCharacter,
                      "teaching_objectives",
                    ).map((objective) => (
                      <li key={objective}>{objective}</li>
                    ))}
                  </ul>
                )}
              </Card>

              <Card
                title="Personality"
                description="Traits that shape this hero's voice and behavior."
              >
                <div className="character-trait-list">
                  {readStringList(selectedCharacter, "personality").map(
                    (trait) => (
                      <Badge key={trait}>{trait}</Badge>
                    ),
                  )}
                </div>
              </Card>

              <Card
                title="Visual Identity"
                description="The artistic direction for this hero."
              >
                <p>
                  {readText(
                    selectedCharacter,
                    "artwork_prompt",
                    "No artwork prompt has been documented yet.",
                  )}
                </p>
              </Card>
            </section>

            <Card
              id="character-bonds"
              title="Character Bonds"
              description="Narrative dynamics this hero shares with the rest of the Canon -- authored directly on the character, distinct from the formal Canon graph below."
              action={
                <Badge tone="brand">{bonds.length} bonds</Badge>
              }
            >
              {bonds.length === 0 ? (
                <p className="character-empty-state">
                  No character bonds authored yet.
                </p>
              ) : (
                // v0.57 -- timeline instead of a stacked list: a dot
                // + connecting rail per bond so the row of names
                // reads at a glance, the narrative dynamic underneath
                // each one rather than competing with it for
                // attention.
                <ul className="character-bond-timeline">
                  {bonds.map((bond) => (
                    <li
                      key={bond.characterId}
                      className="character-bond-timeline-item"
                    >
                      <span
                        className="character-bond-timeline-marker"
                        aria-hidden="true"
                      />

                      <RefChip entity={bond.character} />

                      {bond.dynamic && <p>{bond.dynamic}</p>}
                    </li>
                  ))}
                </ul>
              )}
            </Card>

            <div className="character-detail-grid character-participation-grid">
              <Card
                id="character-story-participation"
                title="Story Participation"
                description="Scenes that feature this hero (FEATURES_CHARACTER, resolved from the Canon graph)."
                action={
                  <Badge tone="brand">
                    {storyAppearances.length} scenes
                  </Badge>
                }
              >
                {storyAppearances.length === 0 ? (
                  <p className="character-empty-state">
                    Not yet featured in any Scene.
                  </p>
                ) : (
                  <>
                    <div className="character-chip-list">
                      {storyAppearances.map((scene) => (
                        <RefChip key={scene.id} entity={scene} />
                      ))}
                    </div>

                    {storyBeats.length > 0 && (
                      // v1.24.0 -- "Story Beat Timeline". Each Scene's own
                      // real, authored `narrative_beat` (the vision doc's
                      // "First Appearance / Discovery" mockup), never a
                      // separate invented sequence -- see
                      // `getCharacterStoryBeats()` in characterProfile.ts.
                      <ol className="character-story-beat-timeline">
                        {storyBeats.map((beat) => (
                          <li
                            key={beat.scene.id}
                            className="character-story-beat-item"
                          >
                            <span
                              className="character-story-beat-dot"
                              aria-hidden="true"
                            />

                            <span className="character-story-beat-label">
                              {beat.narrativeBeatLabel}
                            </span>

                            <RefChip entity={beat.scene} />
                          </li>
                        ))}
                      </ol>
                    )}
                  </>
                )}
              </Card>

              <Card
                id="character-lesson-participation"
                title="Lesson Participation"
                description="Lessons that reach this hero indirectly, through a Scene they already appear in (USES_SCENE -> FEATURES_CHARACTER)."
                action={
                  <Badge tone="brand">
                    {lessonAppearances.length} lessons
                  </Badge>
                }
              >
                {lessonAppearances.length === 0 ? (
                  <p className="character-empty-state">
                    Not yet reached by any Lesson.
                  </p>
                ) : (
                  <ul className="character-lesson-list">
                    {lessonAppearances.map(({ lesson, scene }) => (
                      <li key={lesson.id}>
                        <RefChip entity={lesson} />
                        <small>via {scene.name}</small>
                      </li>
                    ))}
                  </ul>
                )}
              </Card>
            </div>

            <Card
              id="character-artwork-gallery"
              title="Artwork Gallery"
              description="Canonical artwork records for this hero -- turnaround, expression, pose, palette, costume, and prop pieces, each draft or approved, resolved from the Canon graph (HAS_ARTWORK)."
              action={
                <Badge tone="brand">{artworks.length} records</Badge>
              }
            >
              {artworks.length === 0 ? (
                <p className="character-empty-state">
                  No approved or draft artwork recorded yet -- this
                  hero's visual identity still falls back to initials
                  above.
                </p>
              ) : (
                <ul className="character-artwork-list">
                  {artworks.map((artwork) => (
                    <li key={artwork.entity.id}>
                      <div className="character-artwork-list-header">
                        <strong>{artwork.entity.name}</strong>

                        {artwork.portraitSlot && (
                          <Badge tone="brand">Portrait</Badge>
                        )}

                        <Badge
                          tone={
                            artwork.approvalStatus === "approved"
                              ? "success"
                              : "warning"
                          }
                        >
                          {artwork.approvalStatus}
                        </Badge>

                        <Badge tone="neutral">
                          {artwork.category || "uncategorized"}
                        </Badge>
                      </div>

                      {artwork.sourcePrompt && (
                        <p className="character-artwork-prompt">
                          {artwork.sourcePrompt}
                        </p>
                      )}
                    </li>
                  ))}
                </ul>
              )}
            </Card>

            <div
              id="character-animation"
              className="character-studio-section-heading"
            >
              <h3>Animation Canon</h3>

              <p>
                The performance bible for this hero: walk cycle,
                expressions, gestures, voice timing, entrance,
                transformation, and effects -- the foundation for
                shorts and longer-form animation.
              </p>
            </div>

            <section className="character-detail-grid character-animation-grid">
              <Card
                icon={<Icon name="walk" size={16} />}
                title="Walk Cycle"
                description="How this hero moves through the world."
              >
                <p>
                  {readText(
                    selectedCharacter,
                    "walk_cycle",
                    "Not yet authored in the Canon.",
                  )}
                </p>
              </Card>

              <Card
                icon={<Icon name="entrance" size={16} />}
                title="Signature Entrance"
                description="How this hero arrives on screen."
              >
                <p>
                  {readText(
                    selectedCharacter,
                    "signature_entrance",
                    "Not yet authored in the Canon.",
                  )}
                </p>
              </Card>

              <Card
                icon={<Icon name="transformation" size={16} />}
                title="Transformation"
                description="How this hero changes when their power is invoked."
              >
                <p>
                  {readText(
                    selectedCharacter,
                    "transformation",
                    "Not yet authored in the Canon.",
                  )}
                </p>
              </Card>

              <Card
                icon={<Icon name="voice" size={16} />}
                title="Voice Timing"
                description="Pacing and delivery for this hero's dialogue."
              >
                <p>
                  {readText(
                    selectedCharacter,
                    "voice_timing",
                    "Not yet authored in the Canon.",
                  )}
                </p>
              </Card>

              <Card
                icon={<Icon name="expressions" size={16} />}
                title="Expressions"
                description="Signature facial expressions and emotional beats."
              >
                <div className="character-trait-list">
                  {readStringList(selectedCharacter, "expressions")
                    .length > 0 ? (
                    readStringList(
                      selectedCharacter,
                      "expressions",
                    ).map((item) => <Badge key={item}>{item}</Badge>)
                  ) : (
                    <p>Not yet authored in the Canon.</p>
                  )}
                </div>
              </Card>

              <Card
                icon={<Icon name="gestures" size={16} />}
                title="Gestures"
                description="Physical mannerisms that define this hero on screen."
              >
                <div className="character-trait-list">
                  {readStringList(selectedCharacter, "gestures")
                    .length > 0 ? (
                    readStringList(selectedCharacter, "gestures").map(
                      (item) => <Badge key={item}>{item}</Badge>,
                    )
                  ) : (
                    <p>Not yet authored in the Canon.</p>
                  )}
                </div>
              </Card>

              <Card
                icon={<Icon name="effects" size={16} />}
                title="Visual Effects"
                description="Effects that accompany this hero's mathematical power."
              >
                <div className="character-trait-list">
                  {readStringList(selectedCharacter, "visual_effects")
                    .length > 0 ? (
                    readStringList(
                      selectedCharacter,
                      "visual_effects",
                    ).map((item) => <Badge key={item}>{item}</Badge>)
                  ) : (
                    <p>Not yet authored in the Canon.</p>
                  )}
                </div>
              </Card>

              <Card
                icon={<Icon name="catchphrases" size={16} />}
                title="Catchphrases"
                description="Lines this hero is known for."
              >
                {readStringList(selectedCharacter, "catchphrases")
                  .length > 0 ? (
                  <ul className="character-catchphrase-list">
                    {readStringList(
                      selectedCharacter,
                      "catchphrases",
                    ).map((line) => (
                      <li key={line}>&ldquo;{line}&rdquo;</li>
                    ))}
                  </ul>
                ) : (
                  <p>Not yet authored in the Canon.</p>
                )}
              </Card>
            </section>

            <Card
              id="character-relationship-galaxy"
              title="Hero Relationship Galaxy"
              description="Explore this hero's place in the living Numeria canon."
              action={
                <Badge tone="brand">
                  {neighborData?.relationships.length ?? 0}{" "}
                  relationships
                </Badge>
              }
            >
              {neighborsLoading ? (
                <p>Loading hero graph...</p>
              ) : neighborsError ? (
                <p className="inline-error">{neighborsError}</p>
              ) : (
                <RelationshipGraph
                  selectedEntity={selectedCharacter}
                  neighbors={neighborData?.neighbors ?? []}
                  relationships={neighborData?.relationships ?? []}
                  onSelectEntity={handleGalaxyNavigate}
                  voicePulseSignal={voicePulseSignal}
                  previousEntityName={previousCharacterName}
                  onNavigateBack={handleGalaxyBack}
                />
              )}
            </Card>
          </>
        ) : (
          <Card
            title="Forge the First Hero"
            description="Numeria is waiting for its next mathematical character."
          >
            <Button onClick={onCreateCharacter}>
              <Icon name="sparkle" size={15} />
              Forge Hero
            </Button>
          </Card>
        )}
      </main>
    </div>
  );
}
