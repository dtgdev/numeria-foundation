import { useEffect, useMemo, useRef, useState } from "react";
import type { CSSProperties } from "react";

import type { CanonEntity } from "../../../api";
import { validateScene } from "../../../api/scenes";
import DraftStatus from "../../../drafts/DraftStatus";
import { useDraftLane } from "../../../drafts/useDraftLane";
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
import type { CharacterVoiceProfile } from "../../../studios/CharacterStudio/characterProfile";
import {
  computePowerSummary,
  getCharacterBonds,
  getHeroStories,
  readHeroMathematicalSignature,
  readStringList,
  readText,
  readVoiceProfile,
} from "../../../studios/CharacterStudio/characterProfile";
import {
  getBookLocations,
  readStorybookCoverMeta,
} from "../../../studios/StoryStudio/storyProfile";

import {
  buildStoryMathGrounding,
  isGroundingResolved,
  resolveGroundingHero,
} from "./storyGrounding";
import type { MarginSuggestion } from "./copilotProfile";
import type { TitleContext } from "./titleCoPilot";
import type { OpeningContext } from "./openingCoPilot";
import { isManuscriptNearEmpty, composeInsertBelow } from "./openingCoPilot";
import type { DialogueContext } from "./dialogueCoPilot";
import { composeRangeReplace, findDialogueSpan } from "./dialogueCoPilot";
import {
  checkCharacterGuardian,
  checkEducationalCoach,
  computeEmotionScores,
  computeReadingGradeLevel,
  computeStoryCoachNotes,
  computeStoryHealth,
} from "./copilotProfile";
import {
  computeAmbientObservations,
  computeCanonTimeline,
  computeCharacterPresence,
  computeScenePurposeChecklist,
  computeSceneFrame,
  computeStoryEnergy,
} from "./livingCompanionProfile";

import HeroStoryInvitation from "./components/HeroStoryInvitation/HeroStoryInvitation";
import LivingBookOpening from "./components/LivingBookOpening/LivingBookOpening";
import LivingChapterPreview from "./components/LivingChapterPreview/LivingChapterPreview";
import StoryContinuityPanel from "./components/StoryContinuityPanel/StoryContinuityPanel";
import StoryGroundingCard from "./components/StoryGroundingCard/StoryGroundingCard";
import StoryCoPilot from "./components/StoryCoPilot/StoryCoPilot";
import MarginNotes from "./components/MarginNotes/MarginNotes";
import EmotionMeter from "./components/EmotionMeter/EmotionMeter";
import StoryHealthCard from "./components/StoryHealthCard/StoryHealthCard";
import FieldCoPilot from "./components/FieldCoPilot/FieldCoPilot";
import TitleCoPilotPanel from "./components/TitleCoPilotPanel/TitleCoPilotPanel";
import OpeningCoPilotPanel from "./components/OpeningCoPilotPanel/OpeningCoPilotPanel";
import type { DialogueAddresseeOption } from "./components/DialogueCoPilotPanel/DialogueCoPilotPanel";
import DialogueCoPilotPanel from "./components/DialogueCoPilotPanel/DialogueCoPilotPanel";

import type { RefineContext } from "./refineCoPilot";
import RefineCoPilotPanel from "./components/RefineCoPilotPanel/RefineCoPilotPanel";
import VoiceCoPilotPanel from "./components/VoiceCoPilotPanel/VoiceCoPilotPanel";

import SceneFrame from "./components/SceneFrame/SceneFrame";
import StoryPulse from "./components/StoryPulse/StoryPulse";
import CharacterPresence from "./components/CharacterPresence/CharacterPresence";
import CanonTimeline from "./components/CanonTimeline/CanonTimeline";

import "./LivingStoryCanvas.css";

interface LivingStoryCanvasProps {
  open: boolean;
  /** The hero this Canvas was opened for -- carried, unmodified, from
   * v3.9.1's `sceneCreatorContext` (Stories tab "Create Story") or
   * `null` for the generic toolbar/Story Studio "+ Forge Story" entry
   * points, which have no hero preselected. See the release doc's
   * "Declined, with reasons" for what the hero-less path skips. */
  character: CanonEntity | null;
  /** v4.3.0 -- "Mathematical Story Grounding" (Task 3). The Book
   * the writer was looking at when they opened Story Forge with no
   * hero preselected (e.g. StoryStudio's "+ Forge Story" toolbar
   * button while a Book is expanded) -- `null` when neither a hero
   * nor a Book context is known. Lets this Canvas auto-resolve a
   * hero from the Book's real cast instead of showing "No hero
   * selected" when the surrounding Canon already knows the answer. */
  bookContext?: CanonEntity | null;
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

/** Studio Draft Lane: the promotion payload plus screen-only `_ui` text. */
type SceneDraftContent = SceneDraft & { _ui?: { participantsText?: string; conceptsText?: string } };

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

/** v4.8.5 -- mirrors `SceneDraft.summary`'s backend `max_length`
 * (`app/models/creator.py`). Before this, "Validate Chapter" had no
 * upper bound at all client-side (only the `< 10` minimum below), so
 * an author writing a long, dialogue-rich manuscript got no warning
 * until the backend rejected the request outright with a 422 --
 * confusing even now that the real reason is visible (see
 * `docs/architecture/API_CLIENT_ERROR_HANDLING.md`'s v4.8.4 fix).
 * Catching it here means the author sees a plain-language nudge while
 * still writing, not a failed validation after the fact. */
const SCENE_SUMMARY_MAX_LENGTH = 20000;

function getFieldErrors(draft: SceneDraft): FieldErrors {
  const errors: FieldErrors = {};

  if (draft.name.trim().length < 2) {
    errors.name = "Chapter title must contain at least 2 characters.";
  }

  if (draft.summary.trim().length < 10) {
    errors.summary = "Chapter text must contain at least 10 characters.";
  } else if (draft.summary.trim().length > SCENE_SUMMARY_MAX_LENGTH) {
    errors.summary = `Chapter text is too long (${draft.summary.trim().length.toLocaleString()} of ${SCENE_SUMMARY_MAX_LENGTH.toLocaleString()} characters max). Trim it down before validating.`;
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

/** v4.0.2 -- "Contextual Opening Co-Pilot" (Task 4, "prior Scene
 * summary when available"). Scene entities carry no explicit
 * chapter-order field of their own, so -- the same honest,
 * already-established pattern this file's own `countScenesInBook()`
 * and `readStorybookCoverMeta()`'s page-count estimate both use --
 * this reads real Scene id ordering as a stand-in for authored order
 * within the Book, and returns the last one's real `summary`. Empty
 * string (not a fabricated placeholder) when the Book has no Scenes
 * yet. */
function getPriorSceneSummary(bookId: string | null, entities: CanonEntity[]): string {
  if (!bookId) return "";

  const scenesInBook = entities
    .filter((entity) => entity.type === "Scene")
    .filter((entity) => {
      const book = entity.data.book;
      const id =
        book && typeof book === "object"
          ? (book as { id?: unknown }).id
          : undefined;
      return id === bookId;
    })
    .sort((a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0));

  const lastScene = scenesInBook[scenesInBook.length - 1];
  if (!lastScene) return "";

  return typeof lastScene.data.summary === "string" ? lastScene.data.summary : "";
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
  character: explicitCharacter,
  bookContext = null,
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

  // v4.3.0 -- "Mathematical Story Grounding" (Task 3). A hero the
  // writer picked from a "Who leads this chapter?" chooser (rendered
  // by StoryGroundingCard below) when `resolveGroundingHero()` found
  // more than one real candidate and couldn't auto-select. Reset
  // whenever the Canvas closes or a genuinely new explicit hero
  // arrives, so a stale pick never leaks into an unrelated session.
  const [manualCharacter, setManualCharacter] = useState<CanonEntity | null>(null);

  useEffect(() => {
    if (!open) setManualCharacter(null);
  }, [open]);

  useEffect(() => {
    setManualCharacter(null);
  }, [explicitCharacter?.id, bookContext?.id]);

  // v4.3.0 -- "Mathematical Story Grounding" (Task 3, "Automatic
  // Context Recovery"). Real resolution order: explicit hero -> this
  // Book's real cast -> a user pick among several -> a Concept's real
  // `guardian`. The "scene-participant" step from the PRD's order is
  // an honest no-op at this entry point: `draft.participants` starts
  // empty (see the effect below) and is itself seeded *from* whichever
  // hero this resolves to, not the other way around -- see the
  // release doc's "Declined, with reasons".
  const heroResolution = useMemo(
    () =>
      resolveGroundingHero({
        explicitCharacter,
        manualCharacter,
        bookContext,
        participantCharacters: [],
        entities,
        entitiesById,
      }),
    [explicitCharacter, manualCharacter, bookContext, entities, entitiesById],
  );

  const character = heroResolution.character;

  function chooseGroundingHero(id: string) {
    const picked = entitiesById.get(id);
    if (picked) setManualCharacter(picked);
  }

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

  const targetBook: CanonEntity | null = bookContext ?? heroStories[0]?.book ?? null;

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

  // v4.0.1 -- "Contextual Story Co-Pilot" (Task 3). Same DNA fetch
  // v4.0.0 already added above -- this just also keeps the whole
  // resolved signature (not only `mathematicalArtifact`) around, so
  // the Title Co-Pilot's context can reuse hero title/symbol/domain
  // without a second DNA read.
  const heroSignature = readHeroMathematicalSignature(heroDna);
  const heroArtifact = heroSignature?.mathematicalArtifact || "";

  // v4.3.0 -- "Mathematical Story Grounding" (Task 4/5). The one
  // shared object every Co-Pilot module below reads hero/symbol/
  // domain/concept context from, instead of each rebuilding it from
  // `heroSignature`/`targetBook` independently.
  const grounding = useMemo(
    () =>
      buildStoryMathGrounding({
        heroResolution,
        heroSignature,
        bookContext: targetBook,
        entities,
        targetAgeLabel: targetBook ? readStorybookCoverMeta(targetBook).ageGroupLabel : "",
      }),
    [heroResolution, heroSignature, targetBook, entities],
  );

  const groundingResolved = isGroundingResolved(grounding);

  // v4.3.0 -- Task 8's "Grounded in" summary, shared by every
  // FieldCoPilot panel header below.
  const groundedInLabel = groundingResolved
    ? [grounding.heroName, grounding.symbol, grounding.domain]
        .filter(Boolean)
        .join(" \u00b7 ")
    : "";

  // v4.3.0 -- Task 2's gate reason, shown as the disabled trigger's
  // tooltip on Title/Opening/Dialogue/Refine Co-Pilot alike.
  const groundingDisabledReason =
    "Select a hero or mathematical concept for this Scene before Co-Pilot can ground a suggestion.";

  const heroName = character ? readText(character, "name", "This hero") : "";
  const signatureQuote = character
    ? readText(character, "signature_quote", "")
    : "";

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

  // v4.0.1 -- "Contextual Story Co-Pilot" (Task 5, "Preview Before
  // Apply" -- "Applying a title must support undo"). A single-level
  // undo: the title just before the most recent Co-Pilot-driven
  // change, cleared the moment the author edits the title by hand
  // (see `updateField()` below) so "Undo" never reaches further back
  // than the author would expect.
  const [previousTitle, setPreviousTitle] = useState<string | null>(null);

  // v4.0.1 -- Task 1's own visibility rule ("the title field is
  // focused; the field is hovered; the title is empty; the writer
  // explicitly requests help") -- focus/hover are real DOM events,
  // "explicitly requests help" is `FieldCoPilot`'s own open state,
  // and "title is empty" reads `draft.name` directly where this is
  // used below.
  const [titleFieldFocused, setTitleFieldFocused] = useState(false);
  const [titleFieldHovered, setTitleFieldHovered] = useState(false);
  const [titleCoPilotLiveMessage, setTitleCoPilotLiveMessage] = useState("");

  // v4.0.2 -- "Contextual Opening Co-Pilot". Same visibility rule and
  // single-level-undo pattern as the Title Co-Pilot above, applied to
  // the manuscript field instead. `previousManuscript` is shared by
  // every "summary"-targeted suggestion apply (see the generalized
  // `applySuggestedValue()` below), not just opening suggestions --
  // Task 5's "all applied actions must support undo" plus the fact
  // that every v4.0.0 Co-Pilot source already writes through the same
  // function meant there was no honest way to give openings undo
  // without also giving it, harmlessly, to Story Coach/Age Lens/
  // Character Guardian applies that happen to target the manuscript.
  const [previousManuscript, setPreviousManuscript] = useState<string | null>(null);
  const [manuscriptFieldFocused, setManuscriptFieldFocused] = useState(false);
  const [manuscriptFieldHovered, setManuscriptFieldHovered] = useState(false);
  const [openingCoPilotLiveMessage, setOpeningCoPilotLiveMessage] = useState("");

  // v4.1.0 -- "Dialogue Co-Pilot" (Task 1 + 7). The manuscript
  // `<textarea>` ref lets us read real `selectionStart`/`selectionEnd`
  // (Task 1's "cursor is inside dialogue / writer highlights
  // dialogue" trigger) without a rich-text editor. `dialogueSelection`
  // is the exact `{start, end, text}` a suggestion will replace;
  // `dialogueAddresseeId` is Task 7's "speaking to" choice, reset
  // whenever the selection changes so a stale addressee never carries
  // across to an unrelated line.
  const manuscriptRef = useRef<HTMLTextAreaElement>(null);
  const [dialogueSelection, setDialogueSelection] = useState<{
    start: number;
    end: number;
    text: string;
  } | null>(null);
  const [dialogueAddresseeId, setDialogueAddresseeId] = useState<string | null>(null);
  const [dialogueCoPilotLiveMessage, setDialogueCoPilotLiveMessage] = useState("");

  // v4.2.0 -- "Refine Co-Pilot" (Task 4).
  const [refineCoPilotLiveMessage, setRefineCoPilotLiveMessage] = useState("");

  // v3.9.2 -- the successful `publishScene()` result waits here,
  // unreported to the caller, until the Return Journey (Task 8)
  // finishes playing -- see `handleReturnJourneyComplete()` below for
  // why this is a ref rather than relying on `published` state alone.
  const pendingPublishRef = useRef<{
    scene: PublishedScene;
    draft: SceneDraft;
  } | null>(null);

  // Studio Draft Lane: once a draft is open, a late-arriving hero or book
  // context must not wipe it (the effect below would reset the fields).
  const laneDraftOpen = useRef(false);

  useEffect(() => {
    if (!open) return;
    if (laneDraftOpen.current) return;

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
    setStage(explicitCharacter ? "invitation" : "writing");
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

  // Studio Draft Lane (Release 1): Scene creation. "Publish Chapter"
  // promotes the draft. Drafts opened for a hero or book stay apart.
  const lane = useDraftLane<SceneDraftContent>({
    kind: "scene",
    scope: `scene-creator:${explicitCharacter?.id ?? bookContext?.id ?? "generic"}`,
    enabled: open,
    title: (content) => content.name.trim() || "Untitled chapter",
    isEmpty: (content) =>
      !content.name.trim() &&
      !content.summary.trim() &&
      (content._ui?.conceptsText ?? "").trim() === "",
  });
  laneDraftOpen.current = Boolean(lane.draftId);

  const draftContent = useMemo<SceneDraftContent>(
    () => ({ ...normalizedDraft, _ui: { participantsText, conceptsText } }),
    [normalizedDraft, participantsText, conceptsText],
  );

  const { update: updateLaneDraft, restored, ackRestored } = lane;

  useEffect(() => {
    if (open && !published) updateLaneDraft(draftContent);
  }, [open, published, draftContent, updateLaneDraft]);

  useEffect(() => {
    if (!restored) return;
    const { _ui, ...fields } = restored;
    laneDraftOpen.current = true;
    setDraft({ ...EMPTY_DRAFT, ...fields, book: fields.book ?? "" });
    setParticipantsText(_ui?.participantsText ?? (fields.participants ?? []).join(", "));
    setConceptsText(_ui?.conceptsText ?? (fields.concepts ?? []).join(", "));
    setValidation(null);
    setPublished(null);
    setStage("writing");
    ackRestored();
  }, [restored, ackRestored]);

  const fieldErrors = useMemo(() => getFieldErrors(normalizedDraft), [
    normalizedDraft,
  ]);
  const formIsComplete = Object.keys(fieldErrors).length === 0;

  function updateField(field: "name" | "summary", value: string) {
    // A manual edit supersedes whatever a Co-Pilot last applied to
    // this same field -- "Undo" should never reach further back than
    // the author's own most recent keystroke.
    if (field === "name") {
      setPreviousTitle(null);
    } else {
      setPreviousManuscript(null);
      // v4.1.0 -- a manual manuscript edit invalidates any
      // previously-detected dialogue selection: its [start, end)
      // indices were computed against the old text and would no
      // longer point at the same span.
      setDialogueSelection(null);
    }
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

  // v4.9.0 -- "Living Story Companion" (Scene Frame + Story Pulse +
  // Character Presence + Living Canon Timeline). All four read from
  // data this Canvas already resolves above (`grounding`,
  // `emotionScores`, `heroArtifact`, `signatureQuote`, `entities`) --
  // nothing here fetches anything new. See `livingCompanionProfile.ts`
  // for the honest-computation rules each one follows.
  const primaryConceptName = grounding.conceptNames[0] ?? "";

  const sceneFrame = useMemo(
    () =>
      computeSceneFrame({
        chapterLabel,
        conceptName: primaryConceptName,
        symbol: grounding.symbol,
        domain: grounding.domain,
        emotionScores,
      }),
    [chapterLabel, primaryConceptName, grounding.symbol, grounding.domain, emotionScores],
  );

  const scenePurposeGoals = useMemo(
    () =>
      computeScenePurposeChecklist({
        summary: draft.summary,
        heroName,
        conceptName: primaryConceptName,
        symbol: grounding.symbol,
        domain: grounding.domain,
      }),
    [draft.summary, heroName, primaryConceptName, grounding.symbol, grounding.domain],
  );

  const ambientObservations = useMemo(
    () =>
      computeAmbientObservations({
        summary: draft.summary,
        heroName,
        heroArtifact,
        conceptName: primaryConceptName,
      }),
    [draft.summary, heroName, heroArtifact, primaryConceptName],
  );

  const storyEnergy = useMemo(
    () => computeStoryEnergy(draft.summary, emotionScores),
    [draft.summary, emotionScores],
  );

  const powerHeadline = character ? computePowerSummary(character).headline : "";
  const companionName = relationshipNames[0] ?? "";

  const characterPresence = useMemo(
    () =>
      computeCharacterPresence({
        summary: draft.summary,
        heroName,
        emotionScores,
        heroArtifact,
        domain: grounding.domain,
        signatureQuote,
        powerHeadline,
        companionName,
      }),
    [
      draft.summary,
      heroName,
      emotionScores,
      heroArtifact,
      grounding.domain,
      signatureQuote,
      powerHeadline,
      companionName,
    ],
  );

  const canonTimeline = useMemo(
    () =>
      computeCanonTimeline({
        bookId: targetBook?.id ?? null,
        characterId: character?.id ?? "",
        entities,
        chapterLabel,
        todayGoalLabel: sceneFrame.goalLabel,
      }),
    [targetBook, character, entities, chapterLabel, sceneFrame.goalLabel],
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

  // v4.0.1 -- "Contextual Story Co-Pilot" (Task 3, "Story-Aware
  // Suggestions"). Every field the PRD names, assembled from context
  // this Canvas already resolves elsewhere for the Story Continuity
  // Panel and Story Co-Pilot -- the only two genuinely new lookups
  // are `existingBookTitles`/`existingSceneTitles` (Task 8's
  // duplicate/conflict list) and `participantNames` (resolving
  // `normalizedDraft.participants` IDs against the same
  // `entitiesById` map `StoryContinuityPanel`'s relationship names
  // already use). The writer never re-enters any of this.
  // v4.0.2 -- pulled out of `titleContext` so `openingContext` below
  // can reuse the exact same resolution instead of recomputing it.
  const participantNames = useMemo(
    () =>
      normalizedDraft.participants
        .map((id) => entitiesById.get(id)?.name)
        .filter((name): name is string => Boolean(name)),
    [normalizedDraft.participants, entitiesById],
  );

  const titleContext = useMemo<TitleContext>(() => {
    const existingBookTitles = entities
      .filter((entity) => entity.type === "Book")
      .map((entity) => entity.name)
      .filter((name): name is string => Boolean(name));

    const existingSceneTitles = entities
      .filter((entity) => entity.type === "Scene")
      .map((entity) => entity.name)
      .filter((name): name is string => Boolean(name));

    return {
      heroName: heroName || "",
      heroTitle: grounding.heroTitle,
      mathematicalDomain: grounding.domain,
      mathematicalSymbol: grounding.symbol,
      signatureQuote,
      signatureArtifact: heroArtifact,
      bookTitle: targetBook?.name ?? "",
      chapterNumber,
      mathematicalTopic: learningGoalLabel,
      learningGoalLabel,
      manuscriptText: draft.summary,
      participantNames,
      relationshipNames,
      locationName: bookLocations[0]?.name ?? "",
      targetAgeLabel: bookMeta?.ageGroupLabel ?? "",
      existingBookTitles,
      existingSceneTitles,
      currentTitle: draft.name,
    };
  }, [
    entities,
    participantNames,
    heroName,
    grounding,
    heroArtifact,
    signatureQuote,
    targetBook,
    chapterNumber,
    learningGoalLabel,
    draft.summary,
    draft.name,
    relationshipNames,
    bookLocations,
    bookMeta,
  ]);

  // Task 8 -- "saved title ideas" are titles already sitting in
  // Margin Notes from an earlier "Save for Later" this session.
  const savedTitleValues = useMemo(
    () =>
      suggestions
        .filter((s) => s.source === "title")
        .map((s) => s.meta?.suggestedValue)
        .filter((value): value is string => Boolean(value)),
    [suggestions],
  );

  // v4.0.2 -- "Contextual Opening Co-Pilot" (Task 4). Reuses every
  // field `titleContext` already resolves, plus the two genuinely new
  // lookups this release needs: `chapterTitle` (the title field the
  // writer may have already filled in) and `priorSceneSummary` (Task
  // 7's "continuity with a prior scene").
  const priorSceneSummary = useMemo(
    () => getPriorSceneSummary(targetBook?.id ?? null, entities),
    [targetBook, entities],
  );

  const openingContext = useMemo<OpeningContext>(
    () => ({
      heroName: heroName || "",
      heroTitle: grounding.heroTitle,
      mathematicalDomain: grounding.domain,
      mathematicalSymbol: grounding.symbol,
      signatureQuote,
      signatureArtifact: heroArtifact,
      bookTitle: targetBook?.name ?? "",
      chapterTitle: draft.name,
      chapterNumber,
      targetAgeLabel: bookMeta?.ageGroupLabel ?? "",
      mathematicalTopic: learningGoalLabel,
      learningGoalLabel,
      participantNames,
      relationshipNames,
      locationName: bookLocations[0]?.name ?? "",
      manuscriptText: draft.summary,
      priorSceneSummary,
    }),
    [
      heroName,
      grounding,
      signatureQuote,
      heroArtifact,
      targetBook,
      draft.name,
      chapterNumber,
      bookMeta,
      learningGoalLabel,
      participantNames,
      relationshipNames,
      bookLocations,
      draft.summary,
      priorSceneSummary,
    ],
  );

  // v4.1.0 -- "Dialogue Co-Pilot" (Task 7, "Relationship Awareness").
  // Every *other* participant already in this Scene's cast, resolved
  // against the hero's own real inline `relationships:` bonds
  // (`getCharacterBonds`, the same field `StoryContinuityPanel`
  // already surfaces) -- never a relationship that isn't real Canon
  // data. The hero itself is excluded; there's no "speaking to
  // yourself" option.
  const dialogueAddresseeOptions = useMemo<DialogueAddresseeOption[]>(() => {
    if (!character) return [];
    const bondsByCharacterId = new Map(
      getCharacterBonds(character).map((bond) => [bond.characterId, bond.dynamic]),
    );
    return normalizedDraft.participants
      .filter((id) => id !== character.id)
      .map((id) => {
        const name = entitiesById.get(id)?.name;
        if (!name) return null;
        return { id, name, dynamic: bondsByCharacterId.get(id) ?? "" };
      })
      .filter((option): option is DialogueAddresseeOption => Boolean(option));
  }, [character, normalizedDraft.participants, entitiesById]);

  const dialogueAddressee = dialogueAddresseeOptions.find(
    (option) => option.id === dialogueAddresseeId,
  );

  // v4.1.0 -- the hero's real Voice Canon (v0.61.0's `voice:` block)
  // and `catchphrases:` list, when authored -- the strongest honest
  // signal Task 2 ("Stay In Character") can ground on. `null`/empty
  // both degrade to empty strings/lists, same convention as every
  // other Character Canon read on this page.
  const heroVoiceProfile: CharacterVoiceProfile | null = character
    ? readVoiceProfile(character)
    : null;
  const heroCatchphrases = character ? readStringList(character, "catchphrases") : [];

  const dialogueContext = useMemo<DialogueContext>(
    () => ({
      heroName: heroName || "",
      heroTitle: grounding.heroTitle,
      mathematicalDomain: grounding.domain,
      mathematicalSymbol: grounding.symbol,
      signatureQuote,
      signatureArtifact: heroArtifact,
      catchphrases: heroCatchphrases,
      voiceArchetype: heroVoiceProfile?.archetype || "",
      voiceEnergy: heroVoiceProfile?.energy || "",
      voiceWarmth: heroVoiceProfile?.warmth || "",
      voiceSignatureLine: heroVoiceProfile?.signatureLine || "",
      bookTitle: targetBook?.name ?? "",
      chapterTitle: draft.name,
      chapterNumber,
      targetAgeLabel: bookMeta?.ageGroupLabel ?? "",
      mathematicalTopic: learningGoalLabel,
      learningGoalLabel,
      locationName: bookLocations[0]?.name ?? "",
      participantNames,
      selectedDialogue: dialogueSelection?.text ?? "",
      manuscriptText: draft.summary,
      addresseeName: dialogueAddressee?.name ?? "",
      addresseeDynamic: dialogueAddressee?.dynamic ?? "",
    }),
    [
      heroName,
      grounding,
      signatureQuote,
      heroArtifact,
      heroCatchphrases,
      heroVoiceProfile,
      targetBook,
      draft.name,
      chapterNumber,
      bookMeta,
      learningGoalLabel,
      bookLocations,
      participantNames,
      dialogueSelection,
      draft.summary,
      dialogueAddressee,
    ],
  );

  // v4.1.0 -- Task 1's own trigger condition. Reads the real
  // `<textarea>` selection: a non-empty highlighted range wins
  // outright ("the writer highlights dialogue"); otherwise falls back
  // to `findDialogueSpan()`'s cursor-inside-quotes heuristic ("the
  // cursor is inside dialogue"). Clears to `null` -- not left stale --
  // when neither condition holds, so the trigger honestly hides
  // itself instead of pointing at dialogue that isn't there anymore.
  function updateDialogueSelection() {
    const node = manuscriptRef.current;
    if (!node) return;

    const { selectionStart, selectionEnd } = node;

    if (
      selectionStart !== null &&
      selectionEnd !== null &&
      selectionStart !== selectionEnd
    ) {
      setDialogueSelection({
        start: selectionStart,
        end: selectionEnd,
        text: draft.summary.slice(selectionStart, selectionEnd),
      });
      return;
    }

    const cursor = selectionStart ?? 0;
    const span = findDialogueSpan(draft.summary, cursor);
    setDialogueSelection(span);
  }

  // v4.2.0 -- "Refine Co-Pilot" (Task 4). A smaller context than
  // Title/Opening/Dialogue's -- Refine has no addressee/location/
  // learning-goal fields to ground templates in, since it never
  // generates new content, only rewrites the manuscript already
  // written.
  const refineContext = useMemo<RefineContext>(
    () => ({
      heroName: heroName || "",
      heroTitle: grounding.heroTitle,
      mathematicalDomain: grounding.domain,
      mathematicalSymbol: grounding.symbol,
      signatureArtifact: heroArtifact,
      signatureQuote,
      targetAgeLabel: bookMeta?.ageGroupLabel ?? "",
      manuscriptText: draft.summary,
    }),
    [heroName, grounding, heroArtifact, signatureQuote, bookMeta, draft.summary],
  );

  function handleSuggest(suggestion: MarginSuggestion) {
    setSuggestions((current) => [...current, suggestion]);
  }

  // v4.0.1 -- generalized from v4.0.0's `applySuggestedSummary` so a
  // `MarginSuggestion` can target either `draft.summary` (every
  // v4.0.0 source) or `draft.name` (the new Title Co-Pilot, Task 6:
  // "do not create a second suggestion architecture"). `field`
  // defaults to `"summary"`, so every pre-existing call site below
  // that doesn't pass one keeps its v4.0.0 behavior unchanged.
  function applySuggestedValue(
    id: string,
    value: string,
    field: "name" | "summary" = "summary",
  ) {
    if (field === "name") {
      setPreviousTitle(draft.name);
      setDraft((current) => ({ ...current, name: value }));
    } else {
      setPreviousManuscript(draft.summary);
      setDraft((current) => ({ ...current, summary: value }));
    }
    // A harmless no-op when `id` isn't in the list yet -- the Title
    // Co-Pilot's own "Use Title"/"Edit First" fast paths (see
    // `applyTitleSuggestionNow`/`applyTitleSuggestionEditedNow`
    // below) call this directly with a suggestion that was never
    // pushed into `suggestions`, reusing this exact codepath without
    // first flashing the idea through the visible Margin Notes list.
    setSuggestions((current) => current.filter((s) => s.id !== id));
    setValidation(null);
    setPublished(null);
  }

  // The one real "apply a suggestion" codepath -- `MarginNotes`' own
  // Apply button (`handleApplySuggestion` below) and the Title
  // Co-Pilot's "Use Title" fast path both funnel through this same
  // function, per Task 6.
  function applySuggestion(suggestion: MarginSuggestion) {
    const field = suggestion.field ?? "summary";

    // v4.1.0 -- "Dialogue Co-Pilot" (Task 5). Checked first since a
    // range-scoped replace is the most specific edit a suggestion can
    // carry -- it targets one exact substring, not the whole field
    // (`proposedSummary`) or a regex match anywhere in it
    // (`wordSwap`).
    if (suggestion.rangeReplace) {
      const composed = composeRangeReplace(
        draft.summary,
        suggestion.rangeReplace.start,
        suggestion.rangeReplace.end,
        suggestion.rangeReplace.replacement,
      );
      applySuggestedValue(suggestion.id, composed, field);
      setDialogueSelection(null);
      return;
    }

    if (suggestion.proposedSummary) {
      applySuggestedValue(suggestion.id, suggestion.proposedSummary, field);
      return;
    }

    if (suggestion.wordSwap) {
      const pattern = new RegExp(`\\b${escapeRegExp(suggestion.wordSwap.find)}\\b`, "i");
      const base = field === "name" ? draft.name : draft.summary;
      applySuggestedValue(
        suggestion.id,
        base.replace(pattern, suggestion.wordSwap.replaceWith),
        field,
      );
      return;
    }

    // Passive observation with nothing to apply -- dismiss only.
    setSuggestions((current) => current.filter((s) => s.id !== suggestion.id));
  }

  function handleApplySuggestion(id: string) {
    const suggestion = suggestions.find((s) => s.id === id);
    if (!suggestion) return;
    applySuggestion(suggestion);
  }

  function handleApplySuggestionEdited(id: string, editedText: string) {
    const suggestion = suggestions.find((s) => s.id === id);
    applySuggestedValue(id, editedText, suggestion?.field ?? "summary");
  }

  // v4.0.1 -- Title Co-Pilot's own "Use Title" / "Edit First" actions
  // (Task 5). Both reuse the exact same apply functions above --
  // `applySuggestion()`/`applySuggestedValue()` -- just called
  // directly with a `MarginSuggestion` the panel just built via
  // `buildTitleSuggestion()`, instead of first requiring the idea to
  // be visible in the shared `suggestions` list.
  function applyTitleSuggestionNow(suggestion: MarginSuggestion) {
    applySuggestion(suggestion);
  }

  function applyTitleSuggestionEditedNow(
    suggestion: MarginSuggestion,
    editedText: string,
  ) {
    applySuggestedValue(suggestion.id, editedText, suggestion.field ?? "name");
  }

  function undoTitleChange() {
    if (previousTitle === null) return;
    setDraft((current) => ({ ...current, name: previousTitle }));
    setPreviousTitle(null);
    setValidation(null);
    setPublished(null);
  }

  // v4.0.2 -- Opening Co-Pilot's own "Use Opening" / "Edit First" /
  // "Insert Below" actions (Task 5). "Use Opening" and "Edit First"
  // reuse the same shared apply functions the Title Co-Pilot's fast
  // paths use above; "Insert Below" is the one genuinely new
  // behavior this release adds -- it composes the suggested opening
  // beneath whatever the writer already has (via
  // `composeInsertBelow()`, in `openingCoPilot.ts`) before handing
  // the result to the same `applySuggestedValue()` every other apply
  // path already uses, so it still gets undo for free.
  function applyOpeningSuggestionNow(suggestion: MarginSuggestion) {
    applySuggestion(suggestion);
  }

  function applyOpeningSuggestionEditedNow(
    suggestion: MarginSuggestion,
    editedText: string,
  ) {
    applySuggestedValue(suggestion.id, editedText, suggestion.field ?? "summary");
  }

  function insertOpeningBelowNow(suggestion: MarginSuggestion) {
    if (!suggestion.proposedSummary) return;
    const composed = composeInsertBelow(draft.summary, suggestion.proposedSummary);
    applySuggestedValue(suggestion.id, composed, "summary");
  }

  // v4.2.0 -- "Refine Co-Pilot" (Task 4). Reuses the exact same
  // `proposedSummary`/`field: "summary"` apply path Title/Opening
  // already established -- no new apply mechanism needed.
  function applyRefineSuggestionNow(suggestion: MarginSuggestion) {
    applySuggestion(suggestion);
  }

  function applyRefineSuggestionEditedNow(
    suggestion: MarginSuggestion,
    editedText: string,
  ) {
    applySuggestedValue(suggestion.id, editedText, suggestion.field ?? "summary");
  }

  function undoManuscriptChange() {
    if (previousManuscript === null) return;
    setDraft((current) => ({ ...current, summary: previousManuscript }));
    setPreviousManuscript(null);
    setValidation(null);
    setPublished(null);
  }

  // v4.1.0 -- Dialogue Co-Pilot's own "Use Line" / "Edit First"
  // actions (Task 5). "Use Line" reuses the shared `applySuggestion()`
  // path above (its new `rangeReplace` branch); "Edit First" is its
  // own function rather than reusing `applySuggestedValue()`'s
  // whole-field-replace convention, since an edited dialogue line
  // still needs to land at the *original* `[start, end)` range, not
  // replace the entire manuscript.
  function applyDialogueSuggestionNow(suggestion: MarginSuggestion) {
    applySuggestion(suggestion);
  }

  function applyDialogueSuggestionEditedNow(
    suggestion: MarginSuggestion,
    editedText: string,
  ) {
    if (!suggestion.rangeReplace) return;
    const composed = composeRangeReplace(
      draft.summary,
      suggestion.rangeReplace.start,
      suggestion.rangeReplace.end,
      editedText,
    );
    applySuggestedValue(suggestion.id, composed, suggestion.field ?? "summary");
    setDialogueSelection(null);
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
      const promotion = await lane.promote(draftContent);
      const result = promotion.result as PublishedScene;
      lane.finish();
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
      {/* v4.5.0 -- "Living Story Workspace" (Tasks 2 + 12, "Living Book
       * Header" / "Persistent Orientation"). The Book -> Chapter ->
       * Scene hierarchy the writer is inside, always visible -- the
       * Scene segment reads the live chapter-title field so it stays
       * true to whatever the author is actually naming this scene,
       * never a fabricated placeholder once they've started typing. */}
      <header className="living-story-canvas-topbar">
        <span className="living-story-canvas-topbar-title living-story-canvas-orientation">
          <span className="living-story-canvas-orientation-book">
            {targetBook?.name ?? "New Story"}
          </span>
          <span className="living-story-canvas-orientation-sep" aria-hidden="true">
            &rsaquo;
          </span>
          <span className="living-story-canvas-orientation-chapter">{chapterLabel}</span>
          <span className="living-story-canvas-orientation-sep" aria-hidden="true">
            &rsaquo;
          </span>
          <span className="living-story-canvas-orientation-scene">
            {draft.name.trim() || "Untitled scene"}
          </span>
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
                  &ldquo;{signatureQuote}&rdquo;
                </p>
              )}
            </div>
          </div>

          <p className="living-story-canvas-recap">{recap}</p>

          <div className="living-story-canvas-context-strip">
            <Badge tone="brand">{chapterLabel}</Badge>
            <span>{learningGoalLabel}</span>
          </div>

          <StoryGroundingCard
            grounding={grounding}
            onChooseHero={chooseGroundingHero}
          />

          <StoryContinuityPanel
            heroName={heroName}
            bookTitle={targetBook?.name ?? null}
            mathematicalTopic={learningGoalLabel}
            mathematicalSymbol={grounding.symbol}
            relationshipNames={relationshipNames}
            locationName={bookLocations[0]?.name ?? ""}
            lessonName=""
          />

          {/* v4.9.0 -- "Living Story Companion". Two more read-only
              sidebar cards in the same family as `StoryContinuityPanel`
              above -- "what is the hero doing right now" and "where
              does this chapter sit in the story", both computed live
              from the manuscript and Canon rather than authored. */}
          <CharacterPresence heroName={heroName} presence={characterPresence} />

          <CanonTimeline timeline={canonTimeline} />
        </section>

        <section className="living-story-canvas-page living-story-canvas-page-right">
          {!formIsComplete && showFieldErrors && (
            <StatusMessage tone="warning" title="This chapter isn't ready yet">
              Give the chapter a title and a little more of the story before
              validating.
            </StatusMessage>
          )}

          <div
            className={`living-story-canvas-title-row ${
              titleFieldFocused || titleFieldHovered || !draft.name.trim()
                ? "living-story-canvas-title-row-active"
                : ""
            }`}
            onMouseEnter={() => setTitleFieldHovered(true)}
            onMouseLeave={() => setTitleFieldHovered(false)}
          >
            <div className="living-story-canvas-title-row-header">
              <span className="living-story-canvas-title-row-label">
                Chapter title
              </span>
              {/* v4.0.1 -- "Contextual Story Co-Pilot" (Task 1 + 10).
                  The reusable field-level Co-Pilot pattern's first
                  concrete use: a contextual trigger beside the title
                  field, visible on focus/hover/empty per Task 1's own
                  rule (computed above, passed as `visible`), that
                  opens `TitleCoPilotPanel` anchored beside it -- never
                  a full-screen modal (Task 2). */}
              <FieldCoPilot
                fieldId="chapter-title"
                actionLabel="✨ Suggest Titles"
                visible={
                  titleFieldFocused || titleFieldHovered || !draft.name.trim()
                }
                panelAriaLabel="Title Co-Pilot"
                liveMessage={titleCoPilotLiveMessage}
                forceClose={!open || stage !== "writing"}
                disabled={!groundingResolved}
                disabledReason={groundingDisabledReason}
                groundedInLabel={groundedInLabel}
                specialistLabel="Story Team"
                renderPanel={({ close }) => (
                  <TitleCoPilotPanel
                    context={titleContext}
                    savedTitleValues={savedTitleValues}
                    onSuggest={handleSuggest}
                    onApplyNow={applyTitleSuggestionNow}
                    onApplyEditedNow={applyTitleSuggestionEditedNow}
                    onResultsReady={setTitleCoPilotLiveMessage}
                    close={close}
                  />
                )}
              />
            </div>

            <TextInput
              className="living-story-canvas-title-input"
              value={draft.name}
              invalid={showFieldErrors && Boolean(fieldErrors.name)}
              onChange={(event) => updateField("name", event.target.value)}
              onFocus={() => setTitleFieldFocused(true)}
              onBlur={() => setTitleFieldFocused(false)}
              placeholder="Chapter title..."
            />

            {previousTitle !== null && (
              <button
                type="button"
                className="living-story-canvas-title-undo"
                onClick={undoTitleChange}
              >
                ↶ Undo title change
              </button>
            )}
          </div>

          {/* v4.9.0 -- "Living Story Companion" (Scene Frame). Replaces
              the blank "Chapter title / Story" pair the PRD calls out
              directly with a real, computed banner: which chapter this
              is, what it's really about, and a self-ticking Scene
              Purpose checklist. */}
          <SceneFrame frame={sceneFrame} goals={scenePurposeGoals} />

          <div
            className={`living-story-canvas-manuscript-row ${
              manuscriptFieldFocused ||
              manuscriptFieldHovered ||
              isManuscriptNearEmpty(draft.summary)
                ? "living-story-canvas-manuscript-row-active"
                : ""
            }`}
            onMouseEnter={() => setManuscriptFieldHovered(true)}
            onMouseLeave={() => setManuscriptFieldHovered(false)}
          >
            <div className="living-story-canvas-manuscript-row-header">
              <span className="living-story-canvas-manuscript-row-label">Story</span>
              {/* v4.0.2 -- "Contextual Opening Co-Pilot" (Task 1 + 10).
                  Second concrete use of the reusable `FieldCoPilot`
                  pattern -- same visibility rule (focused / hovered /
                  near-empty / explicitly opened), anchored beside the
                  manuscript instead of the title field. */}
              <FieldCoPilot
                fieldId="manuscript-opening"
                actionLabel="✨ Suggest Openings"
                visible={
                  manuscriptFieldFocused ||
                  manuscriptFieldHovered ||
                  isManuscriptNearEmpty(draft.summary)
                }
                panelAriaLabel="Opening Co-Pilot"
                liveMessage={openingCoPilotLiveMessage}
                forceClose={!open || stage !== "writing"}
                disabled={!groundingResolved}
                disabledReason={groundingDisabledReason}
                groundedInLabel={groundedInLabel}
                specialistLabel="Story Team"
                renderPanel={({ close }) => (
                  <OpeningCoPilotPanel
                    context={openingContext}
                    onSuggest={handleSuggest}
                    onApplyNow={applyOpeningSuggestionNow}
                    onApplyEditedNow={applyOpeningSuggestionEditedNow}
                    onInsertBelowNow={insertOpeningBelowNow}
                    onResultsReady={setOpeningCoPilotLiveMessage}
                    close={close}
                  />
                )}
              />

              {/* v4.1.0 -- "Dialogue Co-Pilot" (Task 3). Third
                  concrete use of the `FieldCoPilot` pattern -- unlike
                  Title/Opening (which key visibility off focus/hover
                  of the *whole* field), this one is keyed off having
                  an actual dialogue selection: either the writer
                  highlighted text, or the cursor landed inside a
                  quoted span (`updateDialogueSelection()`). */}
              <FieldCoPilot
                fieldId="manuscript-dialogue"
                actionLabel="✨ Dialogue Co-Pilot"
                visible={dialogueSelection !== null}
                panelAriaLabel="Dialogue Co-Pilot"
                liveMessage={dialogueCoPilotLiveMessage}
                forceClose={!open || stage !== "writing"}
                disabled={!groundingResolved}
                disabledReason={groundingDisabledReason}
                groundedInLabel={groundedInLabel}
                specialistLabel="Story Team"
                renderPanel={({ close }) => (
                  <DialogueCoPilotPanel
                    context={dialogueContext}
                    selection={dialogueSelection ?? { start: 0, end: 0 }}
                    addresseeOptions={dialogueAddresseeOptions}
                    addresseeId={dialogueAddresseeId}
                    onAddresseeChange={setDialogueAddresseeId}
                    onSuggest={handleSuggest}
                    onApplyNow={applyDialogueSuggestionNow}
                    onApplyEditedNow={applyDialogueSuggestionEditedNow}
                    onResultsReady={setDialogueCoPilotLiveMessage}
                    close={close}
                  />
                )}
              />

              {/* v4.2.0 -- "Refine Co-Pilot" (Task 3+4). Fourth
                  concrete use of the `FieldCoPilot` pattern -- keyed
                  off having real manuscript content to refine (the
                  inverse of Opening's near-empty rule), since
                  refining a blank page makes no sense. */}
              <FieldCoPilot
                fieldId="manuscript-refine"
                actionLabel="✨ Refine Writing"
                visible={
                  (manuscriptFieldFocused || manuscriptFieldHovered) &&
                  !isManuscriptNearEmpty(draft.summary)
                }
                panelAriaLabel="Refine Co-Pilot"
                liveMessage={refineCoPilotLiveMessage}
                forceClose={!open || stage !== "writing"}
                disabled={!groundingResolved}
                disabledReason={groundingDisabledReason}
                groundedInLabel={groundedInLabel}
                specialistLabel="Story Team"
                renderPanel={({ close }) => (
                  <RefineCoPilotPanel
                    context={refineContext}
                    onSuggest={handleSuggest}
                    onApplyNow={applyRefineSuggestionNow}
                    onApplyEditedNow={applyRefineSuggestionEditedNow}
                    onResultsReady={setRefineCoPilotLiveMessage}
                    close={close}
                  />
                )}
              />

              {/* v4.4.0 -- "Voice Storytelling" (Task 1). A bespoke
                  trigger + full cinematic overlay, not another
                  `FieldCoPilot` -- Task 2 asks the manuscript to fade
                  behind an immersive recording screen, a different
                  shape of UI than the anchored dropdown every other
                  Co-Pilot above uses. Reuses this same
                  `dialogueSelection` for cursor awareness (Task 5)
                  and `applySuggestedValue()` for undo (Task 14) --
                  no new selection tracking or undo plumbing. */}
              <VoiceCoPilotPanel
                manuscriptText={draft.summary}
                cursorSelection={
                  dialogueSelection
                    ? { start: dialogueSelection.start, end: dialogueSelection.end }
                    : null
                }
                heroName={heroName}
                mathematicalDomain={grounding.domain}
                mathematicalSymbol={grounding.symbol}
                targetAgeLabel={bookMeta?.ageGroupLabel ?? ""}
                groundedInLabel={groundedInLabel}
                specialistLabel="Voice Director"
                onInsert={(composed) => applySuggestedValue("voice-insert", composed, "summary")}
              />
            </div>

            <TextArea
              ref={manuscriptRef}
              className="living-story-canvas-manuscript"
              value={draft.summary}
              invalid={showFieldErrors && Boolean(fieldErrors.summary)}
              onChange={(event) => updateField("summary", event.target.value)}
              onFocus={() => setManuscriptFieldFocused(true)}
              onBlur={() => setManuscriptFieldFocused(false)}
              onSelect={updateDialogueSelection}
              onMouseUp={updateDialogueSelection}
              onKeyUp={updateDialogueSelection}
              placeholder="Once upon a time..."
              rows={10}
            />

            {/* Task 9 -- "Blank-Page Guidance". A calm invitation, not
                an auto-generated suggestion -- nothing here fires a
                Co-Pilot call on its own; the writer still has to open
                the panel above to see any ideas. */}
            {isManuscriptNearEmpty(draft.summary) && !manuscriptFieldFocused && (
              <p className="living-story-canvas-blank-invitation">
                A blank page is waiting. Begin in your own words, or ask
                Co-Pilot for a few opening ideas.
              </p>
            )}

            {previousManuscript !== null && (
              <button
                type="button"
                className="living-story-canvas-manuscript-undo"
                onClick={undoManuscriptChange}
              >
                ↶ Undo last change
              </button>
            )}

            {/* v4.9.0 -- "Living Story Companion" (Story Energy +
                Ambient Observations). Meant to be glanced at while
                writing, directly under the manuscript -- not buried
                further down the page with the other Co-Pilot cards. */}
            <StoryPulse energy={storyEnergy} observations={ambientObservations} />
          </div>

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

          <DraftStatus
            lane={lane}
            onDiscard={() => {
              void lane.discard().then(() => {
                laneDraftOpen.current = false;
                setDraft({ ...EMPTY_DRAFT, book: targetBook?.id ?? "" });
                setParticipantsText(character?.id ?? "");
                setConceptsText("");
                setValidation(null);
              });
            }}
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

            <Button requires="canon.write"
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
