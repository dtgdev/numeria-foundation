import { useEffect, useMemo, useRef, useState } from "react";
import type { CSSProperties } from "react";

import type { CanonEntity } from "../../../api";
import { publishScene, validateScene } from "../../../api/scenes";
import type {
  PublishedScene,
  SceneDraft,
  SceneValidationResult,
} from "../../../api/scenes";
import { getDnaForCharacter } from "../../../api/characterDna";
import type { CharacterDnaDetail } from "../../../api/characterDna";

import { Badge, Button, StatusMessage, TextArea, TextInput } from "../../ui";
import { useStudio } from "../../../hooks";
import { getEntityAccent } from "../../../theme/characterAccent";

import CanonDiagnosticsList from "../CanonDiagnosticsList/CanonDiagnosticsList";

import type {
  CharacterBond,
  CharacterVoiceLineSummary,
  HeroStory,
} from "../../../studios/CharacterStudio/characterProfile";
import {
  getCharacterBonds,
  getHeroStories,
  readHeroMathematicalSignature,
  readText,
} from "../../../studios/CharacterStudio/characterProfile";
import {
  getBookLocations,
  readStorybookCoverMeta,
} from "../../../studios/StoryStudio/storyProfile";

import type { MarginSuggestion } from "./copilotProfile";
import {
  checkCharacterGuardian,
  checkEducationalCoach,
  computeEmotionScores,
  computeReadingGradeLevel,
  computeStoryCoachNotes,
  computeStoryHealth,
} from "./copilotProfile";

import HeroStoryInvitation from "./components/HeroStoryInvitation/HeroStoryInvitation";
import LivingBookOpening from "./components/LivingBookOpening/LivingBookOpening";
import LivingChapterPreview from "./components/LivingChapterPreview/LivingChapterPreview";
import StoryContinuityPanel from "./components/StoryContinuityPanel/StoryContinuityPanel";
import StoryCoPilot from "./components/StoryCoPilot/StoryCoPilot";
import MarginNotes from "./components/MarginNotes/MarginNotes";
import EmotionMeter from "./components/EmotionMeter/EmotionMeter";
import StoryHealthCard from "./components/StoryHealthCard/StoryHealthCard";

import "./LivingStoryCanvas.css";

interface LivingStoryCanvasProps {
  open: boolean;
  /** The hero this Canvas was opened for -- carried, unmodified, from
   * v3.9.1's `sceneCreatorContext` (Stories tab "Create Story") or
   * `null` for the generic toolbar/Story Studio "+ Forge Story" entry
   * points, which have no hero preselected. See the release doc's
   * "Declined, with reasons" for what the hero-less path skips. */
  character: CanonEntity | null;
  onClose: () => void;
  onPublished: (scene: PublishedScene, draft: SceneDraft) => void;
}

type CanvasStage = "invitation" | "opening" | "writing" | "closing";

const EMPTY_DRAFT: SceneDraft = {
  name: "",
  summary: "",
  book: "",
  participants: [],
  concepts: [],
};

function splitList(value: string): string[] {
  return value
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);
}

/** v4.0.0 -- "Story Co-Pilot". Escapes regex metacharacters before a
 * Character Guardian word-swap builds a `\b...\b` pattern from
 * whatever text the author actually wrote (`suggestion.wordSwap.find`
 * is a verbatim substring match, not a fixed constant). */
function escapeRegExp(value: string): string {
  return value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

interface FieldErrors {
  name?: string;
  summary?: string;
}

function getFieldErrors(draft: SceneDraft): FieldErrors {
  const errors: FieldErrors = {};

  if (draft.name.trim().length < 2) {
    errors.name = "Chapter title must contain at least 2 characters.";
  }

  if (draft.summary.trim().length < 10) {
    errors.summary = "Chapter text must contain at least 10 characters.";
  }

  return errors;
}

/** v3.9.2 -- mirrors `resolvePrimaryVoiceLine()`
 * (characterProfile.ts)'s exact tie-break rule (`line_slot &&
 * approved`, first by sorted id), but resolved from the globally-
 * loaded `entities` list via VoiceLine's own embedded `character:
 * {id}` pointer rather than a 1-hop `HAS_VOICE_LINE` neighbor fetch --
 * `LivingStoryCanvas` is mounted at `StudioApplication` level, which
 * has no neighbor fetch for an arbitrary hero the way
 * `CharacterStudio`'s own `neighborData` does for the *selected*
 * character. Same real field, same real rule, different (also real)
 * path to it. */
function resolvePrimaryVoiceLineForCharacter(
  characterId: string,
  entities: CanonEntity[],
): CharacterVoiceLineSummary | null {
  const candidates = entities
    .filter((entity) => {
      if (entity.type !== "VoiceLine") return false;
      const character = entity.data.character;
      const id =
        character && typeof character === "object"
          ? (character as { id?: unknown }).id
          : undefined;
      return id === characterId;
    })
    .map((entity) => ({
      entity,
      approvalStatus: readText(entity, "approval_status", "draft"),
      lineSlot: Boolean(entity.data.line_slot),
      script: readText(entity, "script", ""),
      fallbackText: readText(entity, "fallback_text", ""),
      audioPath: readText(entity, "audio_path", ""),
    }))
    .sort((a, b) => a.entity.id.localeCompare(b.entity.id));

  return (
    candidates.find(
      (line) => line.lineSlot && line.approvalStatus === "approved",
    ) ?? null
  );
}

/** How many Scenes this Book already has, from the same denormalized
 * `Scene.book: {id}` pointer `getPrimaryBook()`/`getHeroStories()`
 * already read elsewhere in this app -- "Current Chapter" is this
 * count plus one (the chapter about to be written), an honest
 * computed derivation rather than a stored field. */
function countScenesInBook(bookId: string, entities: CanonEntity[]): number {
  return entities.filter((entity) => {
    if (entity.type !== "Scene") return false;
    const book = entity.data.book;
    const id =
      book && typeof book === "object"
        ? (book as { id?: unknown }).id
        : undefined;
    return id === bookId;
  }).length;
}

function prefersReducedMotion(): boolean {
  try {
    return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  } catch {
    return false;
  }
}

/** v3.9.2 -- "The Living Story Canvas". Replaces `SceneCreatorDialog`
 * as the Studio's *presentation* layer for writing a Scene -- Task 9
 * ("Existing Infrastructure") is explicit that Canon validation,
 * publishing, the AI provider abstraction, and the Book/Scene model
 * are reused without modification, so this component calls the exact
 * same `validateScene`/`publishScene` (api/scenes.ts) `SceneCreatorDialog`
 * already called, on the exact same `SceneDraft` shape. Only the
 * container changes: a full-screen cinematic journey (Hero Story
 * Invitation -> Living Book Opening -> the writing Canvas itself ->
 * a mirrored Return Journey) instead of a modal form. */
export default function LivingStoryCanvas({
  open,
  character,
  onClose,
  onPublished,
}: LivingStoryCanvasProps) {
  const { entities } = useStudio();

  const entitiesById = useMemo(() => {
    const map = new Map<string, CanonEntity>();
    for (const entity of entities) {
      map.set(entity.id, entity);
    }
    return map;
  }, [entities]);

  // v3.9.2 -- reuses `getHeroStories()` (v3.9.1, unmodified) purely
  // to find which Book(s) this hero is a primary character on;
  // `storyAppearances` is passed as `[]` because this mount point has
  // no per-hero neighbor fetch, and this call only needs the list of
  // Books, not the per-Book scene tally (`countScenesInBook()` above
  // computes that honestly from the same global `entities` list).
  const heroStories: HeroStory[] = useMemo(() => {
    if (!character) return [];
    return getHeroStories(character, [], entities);
  }, [character, entities]);

  const targetBook: CanonEntity | null = heroStories[0]?.book ?? null;

  const chapterNumber = targetBook
    ? countScenesInBook(targetBook.id, entities) + 1
    : 1;
  const chapterLabel = `Chapter ${chapterNumber}`;

  const bookMeta = targetBook ? readStorybookCoverMeta(targetBook) : null;
  const learningGoalLabel =
    bookMeta?.learningThemeLabel ||
    "A new mathematical adventure begins.";

  const bookLocations = targetBook
    ? getBookLocations(targetBook, entitiesById)
    : [];

  const relationshipNames = character
    ? getCharacterBonds(character)
        .map((bond: CharacterBond) => entitiesById.get(bond.characterId)?.name)
        .filter((name): name is string => Boolean(name))
        .slice(0, 4)
    : [];

  const primaryVoiceLine = character
    ? resolvePrimaryVoiceLineForCharacter(character.id, entities)
    : null;

  const portraitPath = character
    ? readText(character, "portrait_path", "")
    : "";

  // v4.0.0 -- "Story Co-Pilot" (Character Guardian). Same
  // `getDnaForCharacter()` call + `cancelled`-guard pattern
  // `StoryStudio.tsx` already uses for its own hero DNA fetch --
  // `LivingStoryCanvas` didn't need a hero's `CharacterDna` before
  // this release (v3.9.2 only ever read Character/Book/VoiceLine
  // fields), so this is a new fetch, not a reused one.
  const [heroDna, setHeroDna] = useState<CharacterDnaDetail | null>(null);

  useEffect(() => {
    if (!character) {
      setHeroDna(null);
      return;
    }

    let cancelled = false;
    setHeroDna(null);

    getDnaForCharacter(character.id)
      .then((detail) => {
        if (!cancelled) setHeroDna(detail);
      })
      .catch(() => {
        if (!cancelled) setHeroDna(null);
      });

    return () => {
      cancelled = true;
    };
  }, [character?.id]);

  const heroArtifact =
    readHeroMathematicalSignature(heroDna)?.mathematicalArtifact || "";

  const heroName = character ? readText(character, "name", "This hero") : "";

  const [stage, setStage] = useState<CanvasStage>("writing");
  const [draft, setDraft] = useState<SceneDraft>(EMPTY_DRAFT);
  const [participantsText, setParticipantsText] = useState("");
  const [conceptsText, setConceptsText] = useState("");
  const [validation, setValidation] = useState<SceneValidationResult | null>(
    null,
  );
  const [published, setPublished] = useState<PublishedScene | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [showFieldErrors, setShowFieldErrors] = useState(false);

  const [suggestions, setSuggestions] = useState<MarginSuggestion[]>([]);

  // v3.9.2 -- the successful `publishScene()` result waits here,
  // unreported to the caller, until the Return Journey (Task 8)
  // finishes playing -- see `handleReturnJourneyComplete()` below for
  // why this is a ref rather than relying on `published` state alone.
  const pendingPublishRef = useRef<{
    scene: PublishedScene;
    draft: SceneDraft;
  } | null>(null);

  useEffect(() => {
    if (!open) return;

    setDraft({
      ...EMPTY_DRAFT,
      book: targetBook?.id ?? "",
    });
    setParticipantsText(character?.id ?? "");
    setConceptsText("");
    setValidation(null);
    setPublished(null);
    setError("");
    setShowFieldErrors(false);
    setSuggestions([]);
    pendingPublishRef.current = null;

    // Task 1 ("Hero Story Invitation") only makes sense when a real
    // hero is narrating it -- the hero-less generic entry points
    // (toolbar/Story Studio "+ Forge Story") have nothing honest to
    // narrate an invitation with, so they land directly in the
    // writing Canvas. See the release doc's "Declined, with reasons".
    setStage(character ? "invitation" : "writing");
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, character?.id, targetBook?.id]);

  const normalizedDraft = useMemo<SceneDraft>(
    () => ({
      ...draft,
      book: draft.book?.trim() || undefined,
      participants: splitList(participantsText),
      concepts: splitList(conceptsText),
    }),
    [draft, participantsText, conceptsText],
  );

  const fieldErrors = useMemo(() => getFieldErrors(normalizedDraft), [
    normalizedDraft,
  ]);
  const formIsComplete = Object.keys(fieldErrors).length === 0;

  function updateField(field: "name" | "summary", value: string) {
    setDraft((current) => ({ ...current, [field]: value }));
    setValidation(null);
    setPublished(null);
    setError("");
  }

  // v4.0.0 -- "Story Co-Pilot" (Task 1). Passive heuristics
  // (Character Guardian, Educational Coach, Story Coach's own
  // observational notes -- all pure functions in `copilotProfile.ts`)
  // re-scan the manuscript on every change, but only *append* a
  // suggestion the list doesn't already contain (deduped by source +
  // note text) -- re-typing past the same telling-phrase twice
  // shouldn't pile up duplicate margin notes. Nothing here ever
  // touches `draft.summary` itself.
  useEffect(() => {
    if (!draft.summary.trim()) {
      return;
    }

    const found = [
      ...checkCharacterGuardian(draft.summary, heroName || "This hero", heroArtifact),
      ...checkEducationalCoach(draft.summary, heroName || "the hero"),
      ...computeStoryCoachNotes(draft.summary),
    ];

    if (found.length === 0) {
      return;
    }

    setSuggestions((current) => {
      const existing = new Set(current.map((s) => `${s.source}:${s.note}`));
      const toAdd = found.filter((s) => !existing.has(`${s.source}:${s.note}`));
      return toAdd.length > 0 ? [...current, ...toAdd] : current;
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [draft.summary, heroArtifact]);

  const emotionScores = useMemo(
    () => computeEmotionScores(draft.summary),
    [draft.summary],
  );

  const readingGrade = useMemo(
    () => computeReadingGradeLevel(draft.summary),
    [draft.summary],
  );

  const storyHealth = useMemo(
    () =>
      computeStoryHealth({
        summary: draft.summary,
        participantCount: normalizedDraft.participants.length,
        validation,
        guardianFlagCount: suggestions.filter((s) => s.source === "guardian").length,
        educationalFlagCount: suggestions.filter((s) => s.source === "educational").length,
        emotionScores,
        readingGrade,
      }),
    [
      draft.summary,
      normalizedDraft.participants.length,
      validation,
      suggestions,
      emotionScores,
      readingGrade,
    ],
  );

  function handleSuggest(suggestion: MarginSuggestion) {
    setSuggestions((current) => [...current, suggestion]);
  }

  function applySuggestedSummary(id: string, summary: string) {
    setDraft((current) => ({ ...current, summary }));
    setSuggestions((current) => current.filter((s) => s.id !== id));
    setValidation(null);
    setPublished(null);
  }

  function handleApplySuggestion(id: string) {
    const suggestion = suggestions.find((s) => s.id === id);
    if (!suggestion) return;

    if (suggestion.proposedSummary) {
      applySuggestedSummary(id, suggestion.proposedSummary);
      return;
    }

    if (suggestion.wordSwap) {
      const pattern = new RegExp(`\\b${escapeRegExp(suggestion.wordSwap.find)}\\b`, "i");
      applySuggestedSummary(
        id,
        draft.summary.replace(pattern, suggestion.wordSwap.replaceWith),
      );
      return;
    }

    // Passive observation with nothing to apply -- dismiss only.
    setSuggestions((current) => current.filter((s) => s.id !== id));
  }

  function handleApplySuggestionEdited(id: string, editedText: string) {
    applySuggestedSummary(id, editedText);
  }

  function handleIgnoreSuggestion(id: string) {
    setSuggestions((current) => current.filter((s) => s.id !== id));
  }

  async function handleValidate() {
    setShowFieldErrors(true);
    setError("");
    setPublished(null);

    if (!formIsComplete) return;

    setBusy(true);
    try {
      const result = await validateScene(normalizedDraft);
      setValidation(result);
    } catch (caughtError) {
      setError(
        caughtError instanceof Error
          ? caughtError.message
          : "Chapter validation failed.",
      );
    } finally {
      setBusy(false);
    }
  }

  async function handlePublish() {
    setShowFieldErrors(true);
    setError("");

    if (!formIsComplete || !validation?.valid) return;

    setBusy(true);
    try {
      const result = await publishScene(normalizedDraft);
      setPublished(result);

      // v3.9.2 -- Task 8, "Return Journey": a completed chapter earns
      // the mirrored closing cinematic (and, when there's a hero to
      // return to, their smile + line) before `onPublished()` hands
      // control back to `StudioApplication` -- calling `onPublished`
      // immediately here would flip the caller's `open` prop to
      // `false` mid-ceremony. The hero-less path has no invitation to
      // mirror either, so it reports the publish immediately, same
      // as today.
      if (character) {
        pendingPublishRef.current = { scene: result, draft: normalizedDraft };
        setStage("closing");
      } else {
        onPublished(result, normalizedDraft);
      }
    } catch (caughtError) {
      setError(
        caughtError instanceof Error
          ? caughtError.message
          : "Chapter publication failed.",
      );
    } finally {
      setBusy(false);
    }
  }

  function handleBeginWriting() {
    setStage(prefersReducedMotion() ? "writing" : "opening");
  }

  function handleOpeningComplete() {
    setStage("writing");
  }

  function handleReturnJourneyComplete() {
    const pending = pendingPublishRef.current;
    pendingPublishRef.current = null;
    if (pending) {
      onPublished(pending.scene, pending.draft);
    }
  }

  function handleClose() {
    onClose();
  }

  if (!open) {
    return null;
  }

  const heroInitial = heroName.charAt(0) || "?";
  const accent = character ? getEntityAccent(character) : "#5b6bd6";
  const accentStyle = { "--character-accent": accent } as CSSProperties;

  if (stage === "invitation" && character) {
    return (
      <div className="living-story-canvas-overlay" style={accentStyle}>
        <HeroStoryInvitation
          character={character}
          portraitPath={portraitPath}
          primaryVoiceLine={primaryVoiceLine}
          bookTitle={targetBook?.name ?? null}
          chapterLabel={chapterLabel}
          learningGoalLabel={learningGoalLabel}
          onBegin={handleBeginWriting}
        />
      </div>
    );
  }

  if (stage === "opening") {
    return (
      <LivingBookOpening
        character={character}
        bookTitle={targetBook?.name ?? "A New Adventure"}
        direction="opening"
        onComplete={handleOpeningComplete}
      />
    );
  }

  if (stage === "closing") {
    return (
      <LivingBookOpening
        character={character}
        bookTitle={targetBook?.name ?? "A New Adventure"}
        direction="closing"
        heroLine="Excellent work. Our adventure continues."
        onComplete={handleReturnJourneyComplete}
      />
    );
  }

  // stage === "writing"
  const recap = targetBook
    ? readText(targetBook, "summary", "")
    : "This is the beginning of a new story.";

  return (
    <div
      className="living-story-canvas-overlay living-story-canvas-writing"
      style={accentStyle}
    >
      <header className="living-story-canvas-topbar">
        <span className="living-story-canvas-topbar-title">
          {targetBook?.name ?? "New Story"} &middot; {chapterLabel}
        </span>
        <Button variant="secondary" onClick={handleClose} disabled={busy}>
          Close
        </Button>
      </header>

      <div className="living-story-canvas-book">
        <section className="living-story-canvas-page living-story-canvas-page-left">
          <div className="living-story-canvas-hero-block">
            {portraitPath ? (
              <img
                className="living-story-canvas-hero-portrait"
                src={portraitPath}
                alt=""
              />
            ) : (
              <span
                className="living-story-canvas-hero-initial"
                aria-hidden="true"
              >
                {heroInitial}
              </span>
            )}
            <div>
              <p className="living-story-canvas-hero-name">
                {heroName || "No hero selected"}
              </p>
              {character && (
                <p className="living-story-canvas-hero-quote">
                  &ldquo;{readText(character, "signature_quote", "")}&rdquo;
                </p>
              )}
            </div>
          </div>

          <p className="living-story-canvas-recap">{recap}</p>

          <div className="living-story-canvas-context-strip">
            <Badge tone="brand">{chapterLabel}</Badge>
            <span>{learningGoalLabel}</span>
          </div>

          <StoryContinuityPanel
            heroName={heroName || "No hero selected"}
            bookTitle={targetBook?.name ?? null}
            mathematicalTopic={learningGoalLabel}
            relationshipNames={relationshipNames}
            locationName={bookLocations[0]?.name ?? ""}
            lessonName=""
          />
        </section>

        <section className="living-story-canvas-page living-story-canvas-page-right">
          {!formIsComplete && showFieldErrors && (
            <StatusMessage tone="warning" title="This chapter isn't ready yet">
              Give the chapter a title and a little more of the story before
              validating.
            </StatusMessage>
          )}

          <TextInput
            className="living-story-canvas-title-input"
            value={draft.name}
            invalid={showFieldErrors && Boolean(fieldErrors.name)}
            onChange={(event) => updateField("name", event.target.value)}
            placeholder="Chapter title..."
          />

          <TextArea
            className="living-story-canvas-manuscript"
            value={draft.summary}
            invalid={showFieldErrors && Boolean(fieldErrors.summary)}
            onChange={(event) => updateField("summary", event.target.value)}
            placeholder="Once upon a time..."
            rows={10}
          />

          <div className="living-story-canvas-illustration-placeholder">
            <span aria-hidden="true">🖼️</span>
            <span>Illustration comes later, in Artwork Studio.</span>
          </div>

          <div className="living-story-canvas-cast">
            <label>
              Cast (character IDs)
              <TextInput
                value={participantsText}
                onChange={(event) => {
                  setParticipantsText(event.target.value);
                  setValidation(null);
                  setPublished(null);
                }}
                placeholder="NUM-CHR-000001, NUM-CHR-000002"
              />
            </label>
            <label>
              Concepts (concept IDs)
              <TextInput
                value={conceptsText}
                onChange={(event) => {
                  setConceptsText(event.target.value);
                  setValidation(null);
                  setPublished(null);
                }}
                placeholder="NUM-CON-000002"
              />
            </label>
          </div>

          <LivingChapterPreview
            chapterTitle={draft.name}
            summary={draft.summary}
            portraitPath={portraitPath}
            heroInitial={heroInitial}
          />

          <EmotionMeter scores={emotionScores} />

          <StoryHealthCard health={storyHealth} />

          <MarginNotes
            suggestions={suggestions}
            onApply={handleApplySuggestion}
            onApplyEdited={handleApplySuggestionEdited}
            onIgnore={handleIgnoreSuggestion}
          />

          <StoryCoPilot
            partial={{
              name: draft.name,
              summary: draft.summary,
              book: draft.book,
              participants: normalizedDraft.participants,
              concepts: normalizedDraft.concepts,
            }}
            onSuggest={handleSuggest}
          />

          {error && (
            <StatusMessage tone="danger" title="Something went wrong">
              {error}
            </StatusMessage>
          )}

          {validation && (
            <StatusMessage
              tone={validation.valid ? "success" : "danger"}
              title={
                validation.valid ? "Chapter is ready" : "Chapter needs changes"
              }
            >
              {validation.errors.map((message) => (
                <p key={message}>{message}</p>
              ))}
              {validation.warnings.map((message) => (
                <p key={message}>Warning: {message}</p>
              ))}
            </StatusMessage>
          )}

          {validation && (
            <CanonDiagnosticsList diagnostics={validation.diagnostics} />
          )}

          {published && (
            <StatusMessage tone="success" title="Published to Canon">
              <p>{published.message}</p>
            </StatusMessage>
          )}

          <div className="living-story-canvas-actions">
            <Button
              variant="secondary"
              onClick={handleValidate}
              disabled={busy}
            >
              {busy ? "Working..." : "Validate Chapter"}
            </Button>

            <Button
              onClick={handlePublish}
              disabled={
                busy ||
                !formIsComplete ||
                !validation?.valid ||
                Boolean(published)
              }
            >
              Publish Chapter
            </Button>
          </div>
        </section>
      </div>
    </div>
  );
}
