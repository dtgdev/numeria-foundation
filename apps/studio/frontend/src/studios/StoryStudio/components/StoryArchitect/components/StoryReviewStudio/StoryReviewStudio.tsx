import { useEffect, useMemo, useRef, useState } from "react";
import type { MouseEvent as ReactMouseEvent } from "react";

import { generateAiDraft, getAiStatus } from "../../../../../../api/ai";
import type { StoryArchitectSceneDraft } from "../../../../../../api/storyArchitect";
import { Badge, Button, Dialog, StatusMessage } from "../../../../../../components/ui";
import {
  AUDIENCE_REFINEMENT_ACTIONS,
  buildBookConsistencyChecklist,
  buildCanonAccuracyCheckBrief,
  buildEditorNoteBrief,
  buildFirstDraftBrief,
  buildManuscript,
  chaptersMissingConcept,
  buildSelectionRewriteBrief,
  buildWholeSceneRefinementBrief,
  computeAverageReadingGrade,
  computeRefinementImpact,
  computeStoryReviewScores,
  draftVersionLabel,
  extractPreservedTerms,
  manuscriptTotalWords,
  mathDepthForDomain,
  nextDiffId,
  readingLevelBand,
  REVIEW_REWRITE_ACTIONS,
  REVIEW_REWRITE_LABEL,
  scenesNeedingFirstDraft,
  scenesWithDraft,
  STORY_REFINEMENT_ACTIONS,
  storyScoreStars,
  toneFromEmotions,
} from "../../storyReview";
import type {
  FirstDraftContext,
  ManuscriptChapter,
  RefinementImpactStats,
  ReviewRewriteAction,
  RewriteDiffEntry,
  WholeSceneRefinementContext,
} from "../../storyReview";
import { estimateReadingMinutes } from "../../storyJourney";

import "./StoryReviewStudio.css";

interface StoryReviewStudioProps {
  scenes: StoryArchitectSceneDraft[];
  title: string;
  heroId: string;
  heroName: string;
  conceptName: string;
  /** v4.17.0 -- the book's primary concept's own real Canon
   * `mathematicalDomain` field (e.g. "Calculus"), resolved by
   * `StoryArchitectWorkspace` from `entitiesById`. `undefined`/`null`
   * when the concept can't be resolved -- `mathDepthForDomain()` turns
   * that into an honest "Not available" rather than a guess. */
  conceptMathematicalDomain?: string | null;
  learningGoal: string;
  targetAgeMin: number;
  targetAgeMax: number;
  targetAgeLabel: string;
  draftVersion: number;
  /** v4.18.0 -- "Direct to Draft". When true, Review Studio writes the
   * entire first draft itself the moment it mounts (calling the exact
   * same `handleDraftAll()` the "✨ AI Writes the Rest" button already
   * triggers), so an author who just accepted an AI blueprint lands on
   * a real story instead of an empty manuscript. One-shot: consumed
   * via `onAutoDraftConsumed` as soon as the run starts, so re-opening
   * Review Studio later (e.g. after Close) never re-triggers it. */
  autoDraftAll?: boolean;
  onAutoDraftConsumed?: () => void;
  onClose: () => void;
  onUpdateSceneDraft: (sceneIndex: number, nextDraftText: string) => void;
  onApprove: () => void;
}

/** v4.17.0 -- sequential whole-story refinement queue state. One
 * chapter at a time, reusing the single-Scene `generateAiDraft()`
 * contract (no batch/multi-scene AI call exists in this app -- see
 * v4.16.0's Declined section). */
interface RefinementQueueState {
  action: ReviewRewriteAction;
  chapterIndices: number[];
  position: number;
}

interface RefinementProposalState {
  chapterIndex: number;
  before: string;
  after: string;
  editedAfter: string;
  editing: boolean;
  impact: RefinementImpactStats;
  rationale: string;
}

interface CanonCheckFinding {
  chapterIndex: number;
  chapterTitle: string;
  finding: string;
}

interface SelectionMenuState {
  sceneIndex: number;
  text: string;
  x: number;
  y: number;
}

interface EditorNoteState {
  loading: boolean;
  note: string;
  error: string;
}

/** v4.16.0 -- "AI Story Review & Refinement Studio". "Instead of the
 * AI disappearing after Approve Blueprint, the AI becomes a writing
 * partner" (the PRD's own framing). This is the missing step between
 * Blueprint (scene planning) and the per-scene Write/Review/Approved
 * Guided Story Journey v4.11.0/v4.15.0 already built: a single,
 * calm, manuscript-first read-through of the whole book, an honest
 * deterministic-plus-advisory AI Review Panel, and highlight-to-
 * rewrite editing -- all before the author ever steps into
 * scene-by-scene writing.
 *
 * "Approve Story" here is deliberately NOT the real Canon publish
 * gate ("Approve Blueprint & Create Story" in the Storyboard footer,
 * unchanged since v4.8.0) -- it only locks this draft into each
 * scene's `draft` field and hands control to the existing Guided
 * Story Journey, exactly matching the PRD's own "Approve Story ->
 * Lock Draft -> Begin Guided Scene Journey" (still well before any
 * real Canon write). See `storyReview.ts`'s module doc for the full
 * reconciliation between the PRD's imagined flow and what this app
 * already ships. */
export default function StoryReviewStudio({
  scenes,
  title,
  heroId,
  heroName,
  conceptName,
  conceptMathematicalDomain,
  learningGoal,
  targetAgeMin,
  targetAgeMax,
  targetAgeLabel,
  draftVersion,
  autoDraftAll = false,
  onAutoDraftConsumed,
  onClose,
  onUpdateSceneDraft,
  onApprove,
}: StoryReviewStudioProps) {
  const manuscriptRef = useRef<HTMLDivElement>(null);
  // v4.18.0 -- guards the auto-draft effect against React 18 Strict
  // Mode's development-only double-invocation of effects (which would
  // otherwise fire two overlapping `handleDraftAll()` runs).
  const autoDraftStartedRef = useRef(false);

  const chapters = useMemo(() => buildManuscript(scenes), [scenes]);
  const totalWords = useMemo(() => manuscriptTotalWords(chapters), [chapters]);
  const readingMinutes = estimateReadingMinutes(totalWords);

  const reviewContext = useMemo(
    () => ({ heroId, heroName, conceptName, learningGoal, targetAgeMin, targetAgeMax }),
    [heroId, heroName, conceptName, learningGoal, targetAgeMin, targetAgeMax],
  );

  const scores = useMemo(() => computeStoryReviewScores(scenes, reviewContext), [scenes, reviewContext]);
  const consistency = useMemo(
    () => buildBookConsistencyChecklist(scenes, reviewContext),
    [scenes, reviewContext],
  );
  const stars = storyScoreStars(scores.overall);

  const emptyDraftIndices = useMemo(() => scenesNeedingFirstDraft(scenes), [scenes]);
  const [draftingAll, setDraftingAll] = useState(false);
  const [draftError, setDraftError] = useState("");

  const firstDraftContext: FirstDraftContext = {
    heroName,
    conceptName,
    learningGoal,
    targetAgeLabel,
  };

  // v4.20.0 -- "Living Story Editor". Writing mode keeps the working
  // chrome (control bar, sidebar, AI triggers); Reading mode strips
  // everything back to just the manuscript, full-width, for an
  // uninterrupted read-through. No third "side-by-side" mode -- the
  // v4.17.0 refinement queue already shows Before/After compare.
  const [viewMode, setViewMode] = useState<"writing" | "reading">("writing");

  // v4.20.0 -- which chapter is currently in view, tracked with a real
  // IntersectionObserver over the chapter sections. Drives the Story
  // Journey nav highlight and the Story Flow beat ribbon's glow.
  const [activeChapterIndex, setActiveChapterIndex] = useState(0);

  useEffect(() => {
    const sections = Array.from(
      document.querySelectorAll<HTMLElement>(".story-review-chapter[data-scene-index]"),
    );
    if (sections.length === 0) return;

    const observer = new IntersectionObserver(
      (entries) => {
        const visible = entries
          .filter((entry) => entry.isIntersecting)
          .sort((a, b) => b.intersectionRatio - a.intersectionRatio)[0];
        if (!visible) return;
        const index = Number((visible.target as HTMLElement).dataset.sceneIndex);
        if (!Number.isNaN(index)) setActiveChapterIndex(index);
      },
      { root: manuscriptRef.current, threshold: [0.15, 0.5] },
    );

    sections.forEach((section) => observer.observe(section));
    return () => observer.disconnect();
  }, [chapters.length, viewMode]);

  // v4.20.0 -- Story Flow ribbon segments, derived from each scene's
  // own real, authored `narrative_beat` field (consecutive scenes
  // sharing a beat collapse into one segment). No invented qualitative
  // grades -- just the arc the blueprint actually declares.
  const beatFlow = useMemo(() => {
    const flow: { beat: string; chapterIndexes: number[] }[] = [];
    scenes.forEach((scene, index) => {
      const raw = (scene.narrative_beat || "").trim() || "scene";
      const beat = raw.replace(/[_-]+/g, " ");
      const last = flow[flow.length - 1];
      if (last && last.beat === beat) {
        last.chapterIndexes.push(index);
      } else {
        flow.push({ beat, chapterIndexes: [index] });
      }
    });
    return flow;
  }, [scenes]);

  const [selectionMenu, setSelectionMenu] = useState<SelectionMenuState | null>(null);
  const [rewriteBusy, setRewriteBusy] = useState<ReviewRewriteAction | null>(null);
  const [rewriteError, setRewriteError] = useState("");
  const [pendingDiff, setPendingDiff] = useState<RewriteDiffEntry | null>(null);
  const [acceptedDiffs, setAcceptedDiffs] = useState<RewriteDiffEntry[]>([]);

  const [editorNotes, setEditorNotes] = useState<Record<number, EditorNoteState>>({});

  // v4.17.0 -- Audience & Refinement Controls. Every readout below is a
  // real, deterministic derivation (see storyReview.ts's module doc):
  // reading level from the same Flesch-Kincaid grade the Vocabulary Fit
  // metric already computes, tone from a fixed keyword bucket over the
  // scenes' own real `emotion` text, math depth from the concept's own
  // real Canon `mathematicalDomain` field. None are AI-fabricated.
  const averageGrade = useMemo(() => computeAverageReadingGrade(chapters), [chapters]);
  const readingLevel = useMemo(() => readingLevelBand(averageGrade), [averageGrade]);
  const tone = useMemo(() => toneFromEmotions(scenes), [scenes]);
  const mathDepth = useMemo(
    () => mathDepthForDomain(conceptMathematicalDomain),
    [conceptMathematicalDomain],
  );

  // v4.21.0 -- "Concept Grounding Coach". Deterministic: the chapters
  // (with prose) whose text never mentions the concept by name -- the
  // same honest containment idea the Concept Grounding metric already
  // reports as "X shows up in N/M scenes". Drives the drift panel and
  // the per-chapter "Ground <concept> here" quick action.
  const missingConceptIndices = useMemo(
    () => chaptersMissingConcept(chapters, conceptName || ""),
    [chapters, conceptName],
  );

  const [audienceMenuOpen, setAudienceMenuOpen] = useState(false);
  const [refineMenuOpen, setRefineMenuOpen] = useState(false);
  const [refinementQueue, setRefinementQueue] = useState<RefinementQueueState | null>(null);
  const [refinementProposal, setRefinementProposal] = useState<RefinementProposalState | null>(null);
  const [refinementBusy, setRefinementBusy] = useState(false);
  const [refinementError, setRefinementError] = useState("");
  const [canonCheckReport, setCanonCheckReport] = useState<CanonCheckFinding[] | null>(null);
  const [canonCheckBusy, setCanonCheckBusy] = useState(false);
  const [canonCheckError, setCanonCheckError] = useState("");

  async function handleDraftAll() {
    if (emptyDraftIndices.length === 0) return;
    setDraftingAll(true);
    setDraftError("");

    try {
      const status = await getAiStatus();
      if (!status.configured) {
        setDraftError(status.detail || "AI drafting isn't configured yet.");
        return;
      }

      for (const index of emptyDraftIndices) {
        const scene = scenes[index];
        const result = await generateAiDraft({
          entity_type: "Scene",
          brief: buildFirstDraftBrief(scene, firstDraftContext),
          partial: {},
        });
        const text = typeof result.draft.summary === "string" ? result.draft.summary.trim() : "";
        if (text) {
          onUpdateSceneDraft(index, text);
        }
      }
    } catch (caughtError) {
      setDraftError(
        caughtError instanceof Error ? caughtError.message : "AI drafting failed partway through.",
      );
    } finally {
      setDraftingAll(false);
    }
  }

  // v4.18.0 -- "Direct to Draft" auto-fire. Reuses `handleDraftAll()`
  // wholesale (same AI status check, same per-scene brief, same error
  // handling) rather than duplicating any drafting logic -- the only
  // difference from the manual "✨ AI Writes the Rest" button is *when*
  // it's called. Consumes the one-shot flag immediately so this can
  // never re-run for the same mount (Strict Mode double-invoke) or a
  // later re-open of Review Studio.
  useEffect(() => {
    if (!autoDraftAll || autoDraftStartedRef.current) return;
    autoDraftStartedRef.current = true;
    onAutoDraftConsumed?.();
    void handleDraftAll();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [autoDraftAll]);

  function handleManuscriptMouseUp(event: ReactMouseEvent<HTMLDivElement>) {
    const selection = window.getSelection();
    const text = selection?.toString().trim() ?? "";

    if (!text || text.length < 3 || !selection || selection.rangeCount === 0) {
      setSelectionMenu(null);
      return;
    }

    const anchorNode = selection.anchorNode;
    const chapterEl = (anchorNode instanceof Element ? anchorNode : anchorNode?.parentElement)?.closest(
      "[data-scene-index]",
    );
    const sceneIndex = chapterEl ? Number(chapterEl.getAttribute("data-scene-index")) : null;

    if (sceneIndex === null || Number.isNaN(sceneIndex)) {
      setSelectionMenu(null);
      return;
    }

    const containerRect = manuscriptRef.current?.getBoundingClientRect();
    const rect = selection.getRangeAt(0).getBoundingClientRect();

    setSelectionMenu({
      sceneIndex,
      text,
      x: rect.left + rect.width / 2 - (containerRect?.left ?? 0),
      y: rect.top - (containerRect?.top ?? 0),
    });
    setRewriteError("");

    void event;
  }

  async function handleRewriteAction(action: ReviewRewriteAction) {
    if (!selectionMenu) return;
    const { sceneIndex, text } = selectionMenu;
    const scene = scenes[sceneIndex];
    const fullText = scene.draft.trim() || scene.summary.trim();

    setRewriteBusy(action);
    setRewriteError("");

    try {
      const status = await getAiStatus();
      if (!status.configured) {
        setRewriteError(status.detail || "AI rewriting isn't configured yet.");
        return;
      }

      const result = await generateAiDraft({
        entity_type: "Scene",
        brief: buildSelectionRewriteBrief(action, text, fullText, firstDraftContext),
        partial: {},
      });
      const rewritten = typeof result.draft.summary === "string" ? result.draft.summary.trim() : "";

      if (!rewritten) {
        setRewriteError("The AI didn't return a rewrite -- try again or pick a different action.");
        return;
      }

      setPendingDiff({
        id: nextDiffId(),
        sceneIndex,
        sceneTitle: scene.title || `Scene ${sceneIndex + 1}`,
        action,
        before: text,
        after: rewritten,
        timestamp: Date.now(),
      });
      setSelectionMenu(null);
    } catch (caughtError) {
      setRewriteError(
        caughtError instanceof Error ? caughtError.message : "The rewrite request failed.",
      );
    } finally {
      setRewriteBusy(null);
    }
  }

  function acceptPendingDiff() {
    if (!pendingDiff) return;
    const scene = scenes[pendingDiff.sceneIndex];
    const fullText = scene.draft.trim() || scene.summary.trim();
    const nextText = fullText.includes(pendingDiff.before)
      ? fullText.replace(pendingDiff.before, pendingDiff.after)
      : `${fullText} ${pendingDiff.after}`.trim();

    onUpdateSceneDraft(pendingDiff.sceneIndex, nextText);
    setAcceptedDiffs((current) => [...current, pendingDiff]);
    setPendingDiff(null);
  }

  async function handleEditorNote(chapter: ManuscriptChapter) {
    setEditorNotes((current) => ({
      ...current,
      [chapter.index]: { loading: true, note: "", error: "" },
    }));

    try {
      const status = await getAiStatus();
      if (!status.configured) {
        setEditorNotes((current) => ({
          ...current,
          [chapter.index]: { loading: false, note: "", error: status.detail || "AI review isn't configured yet." },
        }));
        return;
      }

      const result = await generateAiDraft({
        entity_type: "Scene",
        brief: buildEditorNoteBrief(chapter, firstDraftContext),
        partial: {},
      });

      setEditorNotes((current) => ({
        ...current,
        [chapter.index]: {
          loading: false,
          note: result.rationale || "The editor didn't have a note this time.",
          error: "",
        },
      }));
    } catch (caughtError) {
      setEditorNotes((current) => ({
        ...current,
        [chapter.index]: {
          loading: false,
          note: "",
          error: caughtError instanceof Error ? caughtError.message : "Couldn't reach the editor.",
        },
      }));
    }
  }

  function scrollToChapter(index: number) {
    document
      .getElementById(`story-review-chapter-${index}`)
      ?.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  // -------------------------------------------------------------------
  // v4.17.0 -- whole-story refinement queue. One chapter at a time
  // (see storyReview.ts's module doc: no batch/multi-scene AI call
  // exists). Every rewrite must be explicitly Applied -- nothing here
  // ever writes to a scene's `draft` on its own, matching the PRD's
  // central rule that changing audience/refinement goal "must not
  // silently rewrite the story."
  // -------------------------------------------------------------------

  async function runRefinementForChapter(action: ReviewRewriteAction, chapterIndex: number) {
    setRefinementBusy(true);
    setRefinementError("");

    try {
      const status = await getAiStatus();
      if (!status.configured) {
        setRefinementError(status.detail || "AI refinement isn't configured yet.");
        return;
      }

      const chapter = chapters[chapterIndex];
      const preserveTerms = extractPreservedTerms(chapter.text, heroName, conceptName);
      const context: WholeSceneRefinementContext = {
        heroName,
        conceptName,
        learningGoal,
        targetAgeLabel,
        preserveTerms,
      };
      const result = await generateAiDraft({
        entity_type: "Scene",
        brief: buildWholeSceneRefinementBrief(action, chapter, context),
        partial: {},
      });
      const rewritten = typeof result.draft.summary === "string" ? result.draft.summary.trim() : "";

      if (!rewritten) {
        setRefinementError(
          "The AI didn't return a rewrite for this chapter -- try Keep Current or try again.",
        );
        return;
      }

      setRefinementProposal({
        chapterIndex,
        before: chapter.text,
        after: rewritten,
        editedAfter: rewritten,
        editing: false,
        impact: computeRefinementImpact(chapter.text, rewritten, preserveTerms),
        rationale: result.rationale || "",
      });
    } catch (caughtError) {
      setRefinementError(
        caughtError instanceof Error ? caughtError.message : "The refinement request failed.",
      );
    } finally {
      setRefinementBusy(false);
    }
  }

  // v4.21.0 -- `onlyIndices` lets the Concept Grounding Coach target
  // exactly the chapters whose prose never mentions the concept (or a
  // single chapter, from the per-chapter quick action) instead of the
  // whole manuscript. Same queue, same Before/After review, same
  // explicit Apply -- only the chapter list changes.
  function startRefinement(action: ReviewRewriteAction, onlyIndices?: number[]) {
    setAudienceMenuOpen(false);
    setRefineMenuOpen(false);

    if (action === "canon_check") {
      void runCanonCheck();
      return;
    }

    const indices = onlyIndices ?? scenesWithDraft(scenes);
    if (indices.length === 0) {
      setRefinementError(
        "Write at least one chapter's prose first -- there's no manuscript text to refine yet.",
      );
      return;
    }

    setRefinementQueue({ action, chapterIndices: indices, position: 0 });
    void runRefinementForChapter(action, indices[0]);
  }

  function advanceRefinementQueue() {
    setRefinementProposal(null);
    setRefinementQueue((current) => {
      if (!current) return null;
      const nextPosition = current.position + 1;
      if (nextPosition >= current.chapterIndices.length) return null;
      void runRefinementForChapter(current.action, current.chapterIndices[nextPosition]);
      return { ...current, position: nextPosition };
    });
  }

  function applyRefinementProposal() {
    if (!refinementProposal || !refinementQueue) return;
    const finalText = refinementProposal.editing
      ? refinementProposal.editedAfter
      : refinementProposal.after;
    const scene = scenes[refinementProposal.chapterIndex];

    onUpdateSceneDraft(refinementProposal.chapterIndex, finalText);
    setAcceptedDiffs((current) => [
      ...current,
      {
        id: nextDiffId(),
        sceneIndex: refinementProposal.chapterIndex,
        sceneTitle: scene.title || `Scene ${refinementProposal.chapterIndex + 1}`,
        action: refinementQueue.action,
        before: refinementProposal.before,
        after: finalText,
        timestamp: Date.now(),
      },
    ]);
    advanceRefinementQueue();
  }

  function toggleEditRefinement() {
    setRefinementProposal((current) => (current ? { ...current, editing: true } : current));
  }

  function cancelRefinementQueue() {
    setRefinementQueue(null);
    setRefinementProposal(null);
    setRefinementError("");
  }

  async function runCanonCheck() {
    const indices = scenesWithDraft(scenes);
    if (indices.length === 0) {
      setCanonCheckError(
        "Write at least one chapter's prose first -- there's nothing to check yet.",
      );
      return;
    }

    setCanonCheckBusy(true);
    setCanonCheckError("");
    setCanonCheckReport(null);

    try {
      const status = await getAiStatus();
      if (!status.configured) {
        setCanonCheckError(status.detail || "AI review isn't configured yet.");
        return;
      }

      const findings: CanonCheckFinding[] = [];
      for (const index of indices) {
        const chapter = chapters[index];
        const result = await generateAiDraft({
          entity_type: "Scene",
          brief: buildCanonAccuracyCheckBrief(chapter, firstDraftContext),
          partial: {},
        });
        findings.push({
          chapterIndex: index,
          chapterTitle: chapter.title,
          finding: result.rationale || "No specific concerns noted.",
        });
      }

      setCanonCheckReport(findings);
    } catch (caughtError) {
      setCanonCheckError(
        caughtError instanceof Error ? caughtError.message : "The Canon check failed partway through.",
      );
    } finally {
      setCanonCheckBusy(false);
    }
  }

  /** Reuses each `RewriteDiffEntry`'s own stored `before` text -- no
   * separate undo stack needed, matching this app's existing
   * revision-log precedent. */
  function undoAcceptedDiff(diffId: string) {
    const diff = acceptedDiffs.find((entry) => entry.id === diffId);
    if (!diff) return;
    onUpdateSceneDraft(diff.sceneIndex, diff.before);
    setAcceptedDiffs((current) => current.filter((entry) => entry.id !== diffId));
  }

  return (
    <div className="story-review-overlay" role="dialog" aria-modal="true" aria-label="Story Review Studio">
      <div className={`story-review-studio ${viewMode === "reading" ? "story-review-mode-reading" : ""}`}>
        <div className="story-review-topbar">
          <div className="story-review-topbar-left">
            <span className="story-review-eyebrow">STORY REVIEW STUDIO</span>
            <span className="story-review-version">{draftVersionLabel(draftVersion, false)}</span>
          </div>
          {/* v4.20.0 -- Writing/Reading mode toggle replaces the old
              numbered filmstrip (chapter navigation moved to the
              descriptive Story Journey list in the sidebar). */}
          <div className="story-review-mode-toggle" role="tablist" aria-label="View mode">
            <button
              type="button"
              role="tab"
              aria-selected={viewMode === "writing"}
              className={viewMode === "writing" ? "story-review-mode-active" : ""}
              onClick={() => setViewMode("writing")}
            >
              ✍ Writing
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={viewMode === "reading"}
              className={viewMode === "reading" ? "story-review-mode-active" : ""}
              onClick={() => setViewMode("reading")}
            >
              📖 Reading
            </button>
          </div>
          <Button variant="ghost" onClick={onClose}>
            Close
          </Button>
        </div>

        {/* v4.20.0 -- Story Flow ribbon: the arc the blueprint actually
            declares (each scene's real `narrative_beat`), with the
            in-view chapter's beat glowing. Visible in both modes -- it
            reads as part of the book, not the chrome. */}
        {beatFlow.length > 0 && (
          <div className="story-review-beat-ribbon" aria-label="Story flow">
            {beatFlow.map((segment) => (
              <span
                key={`${segment.beat}-${segment.chapterIndexes[0]}`}
                className={
                  segment.chapterIndexes.includes(activeChapterIndex)
                    ? "story-review-beat story-review-beat-active"
                    : "story-review-beat"
                }
              >
                {segment.beat}
              </span>
            ))}
          </div>
        )}

        {/* v4.17.0 -- "Audience & Refinement Controls." Every readout is
            real and deterministic (see storyReview.ts's module doc);
            nothing here is AI-guessed. Hidden entirely in Reading mode. */}
        {viewMode === "writing" && (
        <div className="story-review-control-bar">
          <div className="story-review-control-readouts">
            <span className="story-review-control-chip">
              <span className="story-review-control-chip-label">Audience</span>
              <span className="story-review-control-chip-value">
                {targetAgeLabel || `Ages ${targetAgeMin}–${targetAgeMax}`}
              </span>
            </span>
            <span className="story-review-control-chip">
              <span className="story-review-control-chip-label">Reading level</span>
              <span className="story-review-control-chip-value">{readingLevel}</span>
            </span>
            <span className="story-review-control-chip">
              <span className="story-review-control-chip-label">Tone</span>
              <span className="story-review-control-chip-value">{tone}</span>
            </span>
            <span className="story-review-control-chip">
              <span className="story-review-control-chip-label">Math depth</span>
              <span className="story-review-control-chip-value">{mathDepth}</span>
            </span>
          </div>

          <div className="story-review-control-actions">
            <div className="story-review-control-menu-wrap">
              <Button
                variant="secondary"
                onClick={() => {
                  setAudienceMenuOpen((open) => !open);
                  setRefineMenuOpen(false);
                }}
              >
                Refine for Audience
              </Button>
              {audienceMenuOpen && (
                <div className="story-review-control-menu" role="menu">
                  {AUDIENCE_REFINEMENT_ACTIONS.map((action) => (
                    <button key={action} type="button" onClick={() => startRefinement(action)}>
                      {REVIEW_REWRITE_LABEL[action]}
                    </button>
                  ))}
                </div>
              )}
            </div>

            <div className="story-review-control-menu-wrap">
              <Button
                variant="ghost"
                onClick={() => {
                  setRefineMenuOpen((open) => !open);
                  setAudienceMenuOpen(false);
                }}
              >
                More Refinement Options
              </Button>
              {refineMenuOpen && (
                <div className="story-review-control-menu" role="menu">
                  {STORY_REFINEMENT_ACTIONS.map((action) => (
                    <button key={action} type="button" onClick={() => startRefinement(action)}>
                      {REVIEW_REWRITE_LABEL[action]}
                    </button>
                  ))}
                </div>
              )}
            </div>
          </div>

          {refinementError && <StatusMessage tone="danger">{refinementError}</StatusMessage>}
          {canonCheckError && <StatusMessage tone="danger">{canonCheckError}</StatusMessage>}
          {canonCheckBusy && (
            <StatusMessage tone="info">Checking Canon and mathematical accuracy…</StatusMessage>
          )}
        </div>
        )}

        <div className="story-review-body">
          <div
            className="story-review-manuscript"
            ref={manuscriptRef}
            onMouseUp={viewMode === "writing" ? handleManuscriptMouseUp : undefined}
          >
            <div className="story-review-titlepage">
              <h1>{title || "Untitled Story"}</h1>
              <p className="story-review-titlepage-byline">Generated by Story Architect</p>
              <p className="story-review-titlepage-meta">
                {chapters.length} scene{chapters.length === 1 ? "" : "s"} · {totalWords.toLocaleString()} words · ~{readingMinutes} min read
              </p>
            </div>

            {viewMode === "writing" && emptyDraftIndices.length > 0 && (
              <div className="story-review-draft-banner">
                <p>
                  {emptyDraftIndices.length} scene{emptyDraftIndices.length === 1 ? "" : "s"} still only
                  have a structural synopsis, not written prose.
                </p>
                <Button onClick={handleDraftAll} disabled={draftingAll}>
                  {draftingAll ? "Writing…" : "✨ AI Writes the Rest"}
                </Button>
              </div>
            )}
            {draftError && <StatusMessage tone="danger">{draftError}</StatusMessage>}

            {chapters.map((chapter) => {
              const noteState = editorNotes[chapter.index];
              return (
                <section
                  key={chapter.index}
                  id={`story-review-chapter-${chapter.index}`}
                  className="story-review-chapter"
                  data-scene-index={chapter.index}
                >
                  <div className="story-review-chapter-header">
                    <span className="story-review-chapter-number">Chapter {chapter.chapterNumber}</span>
                    <h2>{chapter.title}</h2>
                    {viewMode === "writing" && !chapter.hasDraft && (
                      <Badge tone="neutral">Synopsis only -- no prose written yet</Badge>
                    )}
                  </div>

                  {noteState?.note && (
                    <div className="story-review-editor-note">
                      <span aria-hidden="true">💡</span> {noteState.note}
                    </div>
                  )}
                  {noteState?.error && <StatusMessage tone="warning">{noteState.error}</StatusMessage>}

                  {chapter.paragraphs.length > 0 ? (
                    chapter.paragraphs.map((paragraph, paragraphIndex) => (
                      <p key={paragraphIndex} className="story-review-paragraph">
                        {paragraph}
                      </p>
                    ))
                  ) : (
                    <p className="story-review-paragraph story-review-paragraph-empty">
                      Nothing written yet.
                    </p>
                  )}

                  {viewMode === "writing" && (
                    <div className="story-review-chapter-actions">
                      <button
                        type="button"
                        className="story-review-editor-note-trigger"
                        onClick={() => handleEditorNote(chapter)}
                        disabled={noteState?.loading}
                      >
                        {noteState?.loading ? "Asking the editor…" : "💡 Ask the Editor about this chapter"}
                      </button>
                      {/* v4.21.0 -- per-chapter grounding quick action, only
                          on chapters whose prose never mentions the concept. */}
                      {conceptName && missingConceptIndices.includes(chapter.index) && (
                        <button
                          type="button"
                          className="story-review-editor-note-trigger story-review-ground-trigger"
                          onClick={() => startRefinement("concept_grounding", [chapter.index])}
                        >
                          📚 Ground {conceptName} here
                        </button>
                      )}
                    </div>
                  )}
                </section>
              );
            })}
          </div>

          {viewMode === "writing" && (
          <aside className="story-review-sidebar">
            {/* v4.20.0 -- "Story Journey": descriptive chapter navigation
                (replaces the old numbered filmstrip). Real titles, a real
                has-prose checkmark, and the in-view chapter highlighted
                from the same IntersectionObserver that drives the beat
                ribbon. */}
            <div className="story-review-sidebar-card story-review-journey">
              <h3>📖 Story Journey</h3>
              <ul>
                {chapters.map((chapter) => (
                  <li key={chapter.index}>
                    <button
                      type="button"
                      className={
                        chapter.index === activeChapterIndex
                          ? "story-review-journey-item story-review-journey-active"
                          : "story-review-journey-item"
                      }
                      onClick={() => scrollToChapter(chapter.index)}
                    >
                      <span
                        className={
                          chapter.hasDraft
                            ? "story-review-journey-mark story-review-journey-mark-done"
                            : "story-review-journey-mark"
                        }
                        aria-hidden="true"
                      >
                        {chapter.hasDraft ? "✓" : "○"}
                      </span>
                      <span className="story-review-journey-title">{chapter.title}</span>
                    </button>
                  </li>
                ))}
              </ul>
            </div>

            <div className="story-review-sidebar-card">
              <div className="story-review-score">
                <span className="story-review-score-stars" aria-hidden="true">
                  {"★".repeat(stars)}
                  {"☆".repeat(5 - stars)}
                </span>
                <span className="story-review-score-number">{scores.overall}%</span>
              </div>
              <dl className="story-review-facts">
                <div>
                  <dt>Age</dt>
                  <dd>{targetAgeLabel}</dd>
                </div>
                <div>
                  <dt>Hero</dt>
                  <dd>{heroName || "Unassigned"}</dd>
                </div>
                <div>
                  <dt>Concept</dt>
                  <dd>{conceptName || "Unassigned"}</dd>
                </div>
                <div>
                  <dt>Goal</dt>
                  <dd>{learningGoal || "Not set"}</dd>
                </div>
              </dl>
            </div>

            {/* v4.21.0 -- Concept Grounding Coach. Every fact shown is
                deterministic (learning goal is the book's own field; the
                chapter list is a real name-mention check); the only AI
                involvement is the explicitly-launched, per-chapter
                reviewable rewrite through the existing v4.17.0 queue --
                nothing applies without the author's Apply. */}
            {conceptName && missingConceptIndices.length > 0 && (
              <div className="story-review-sidebar-card story-review-coach">
                <h3>⚠ Concept Grounding Coach</h3>
                <p className="story-review-coach-goal">
                  <strong>Learning goal:</strong> {learningGoal || "Not set"}
                </p>
                <p className="story-review-coach-finding">
                  <strong>{conceptName}</strong> is never mentioned in{" "}
                  {missingConceptIndices.length} of {chapters.filter((c) => c.hasDraft).length}{" "}
                  written chapter{missingConceptIndices.length === 1 ? "" : "s"}:
                </p>
                <ul className="story-review-coach-list">
                  {missingConceptIndices.map((index) => (
                    <li key={index}>
                      <button type="button" onClick={() => scrollToChapter(index)}>
                        ○ {chapters[index]?.title ?? `Scene ${index + 1}`}
                      </button>
                    </li>
                  ))}
                </ul>
                <Button
                  fullWidth
                  onClick={() => startRefinement("concept_grounding", missingConceptIndices)}
                >
                  ✨ Ground {conceptName} in{" "}
                  {missingConceptIndices.length === 1
                    ? "this chapter"
                    : `${missingConceptIndices.length} chapters`}
                </Button>
                <p className="story-review-coach-note">
                  Name-mention check only -- not a measure of teaching quality. Each rewrite is
                  reviewed chapter-by-chapter before anything is applied.
                </p>
              </div>
            )}

            <div className="story-review-sidebar-card">
              <h3>AI Review Panel</h3>
              <p className="story-review-sidebar-note">Deterministic checks -- computed from this book's own real fields, not fabricated.</p>
              <ul className="story-review-metrics">
                {scores.metrics.map((metric) => (
                  <li key={metric.key}>
                    <div className="story-review-metric-row">
                      <span>{metric.label}</span>
                      <span>{metric.percent}%</span>
                    </div>
                    <div className="story-review-metric-bar">
                      <div className="story-review-metric-bar-fill" style={{ width: `${metric.percent}%` }} />
                    </div>
                    <p className="story-review-metric-detail">{metric.detail}</p>
                  </li>
                ))}
              </ul>
            </div>

            <div className="story-review-sidebar-card">
              <h3>Story Consistency</h3>
              <ul className="story-review-consistency">
                {consistency.map((item) => (
                  <li key={item.key} title={item.detail}>
                    <span aria-hidden="true">{item.met ? "✓" : "○"}</span> {item.label}
                  </li>
                ))}
              </ul>
            </div>

            {acceptedDiffs.length > 0 && (
              <div className="story-review-sidebar-card">
                <h3>Revisions this session</h3>
                <ul className="story-review-revision-log">
                  {acceptedDiffs.map((diff) => (
                    <li key={diff.id} className="story-review-revision-log-item">
                      <span>
                        {REVIEW_REWRITE_LABEL[diff.action]} -- {diff.sceneTitle}
                      </span>
                      <button
                        type="button"
                        className="story-review-revision-undo"
                        onClick={() => undoAcceptedDiff(diff.id)}
                      >
                        Undo
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            )}

            <div className="story-review-approve">
              <p className="story-review-approve-note">
                Everything here stays editable. Approving locks this draft into each scene and opens
                the Guided Scene Journey to refine them one at a time.
              </p>
              <Button onClick={onApprove} fullWidth>
                Approve Story → Begin Guided Scene Journey
              </Button>
            </div>
          </aside>
          )}
        </div>
      </div>

      {selectionMenu && (
        <div
          className="story-review-selection-menu"
          style={{ left: selectionMenu.x, top: selectionMenu.y }}
        >
          {rewriteError && <p className="story-review-selection-error">{rewriteError}</p>}
          {REVIEW_REWRITE_ACTIONS.map((action) => (
            <button
              key={action}
              type="button"
              onClick={() => handleRewriteAction(action)}
              disabled={rewriteBusy !== null}
            >
              {rewriteBusy === action ? "Working…" : REVIEW_REWRITE_LABEL[action]}
            </button>
          ))}
          <button type="button" className="story-review-selection-dismiss" onClick={() => setSelectionMenu(null)}>
            ✕
          </button>
        </div>
      )}

      <Dialog
        open={pendingDiff !== null}
        title={pendingDiff ? `${REVIEW_REWRITE_LABEL[pendingDiff.action]} -- ${pendingDiff.sceneTitle}` : ""}
        onClose={() => setPendingDiff(null)}
        width="large"
        footer={
          <>
            <Button variant="ghost" onClick={() => setPendingDiff(null)}>
              Discard
            </Button>
            <Button onClick={acceptPendingDiff}>Accept Rewrite</Button>
          </>
        }
      >
        {pendingDiff && (
          <div className="story-review-diff">
            <div>
              <p className="story-review-diff-label">Before</p>
              <p className="story-review-diff-text story-review-diff-before">{pendingDiff.before}</p>
            </div>
            <div>
              <p className="story-review-diff-label">After</p>
              <p className="story-review-diff-text story-review-diff-after">{pendingDiff.after}</p>
            </div>
          </div>
        )}
      </Dialog>

      {/* v4.17.0 -- whole-story refinement queue. "The system should
          always preview changes first... Then offer Apply / Edit First
          / Keep Current / Undo" -- Undo lives in the sidebar revision
          log (reuses each accepted diff's own `before` text) rather
          than duplicating a fourth button here. */}
      <Dialog
        open={refinementQueue !== null}
        title={
          refinementQueue
            ? `${REVIEW_REWRITE_LABEL[refinementQueue.action]} -- chapter ${refinementQueue.position + 1} of ${refinementQueue.chapterIndices.length}`
            : ""
        }
        onClose={cancelRefinementQueue}
        width="large"
        footer={
          <>
            <Button variant="ghost" onClick={cancelRefinementQueue}>
              Stop Refining
            </Button>
            <Button
              variant="secondary"
              onClick={advanceRefinementQueue}
              disabled={!refinementProposal || refinementBusy}
            >
              Keep Current
            </Button>
            {refinementProposal && !refinementProposal.editing && (
              <Button variant="secondary" onClick={toggleEditRefinement}>
                Edit First
              </Button>
            )}
            <Button onClick={applyRefinementProposal} disabled={!refinementProposal || refinementBusy}>
              Apply
            </Button>
          </>
        }
      >
        {refinementBusy && !refinementProposal && (
          <StatusMessage tone="info">Writing a reviewable alternative…</StatusMessage>
        )}

        {refinementProposal && (
          <div className="story-review-refinement">
            <div className="story-review-diff">
              <div>
                <p className="story-review-diff-label">Current Version</p>
                <p className="story-review-diff-text story-review-diff-before">
                  {refinementProposal.before}
                </p>
              </div>
              <div>
                <p className="story-review-diff-label">Refined Version</p>
                {refinementProposal.editing ? (
                  <textarea
                    className="story-review-refinement-editor"
                    value={refinementProposal.editedAfter}
                    onChange={(event) =>
                      setRefinementProposal((current) =>
                        current ? { ...current, editedAfter: event.target.value } : current,
                      )
                    }
                    rows={10}
                  />
                ) : (
                  <p className="story-review-diff-text story-review-diff-after">
                    {refinementProposal.after}
                  </p>
                )}
              </div>
            </div>

            <div className="story-review-refinement-impact">
              <h4>Impact</h4>
              <p className="story-review-refinement-impact-line">
                {refinementProposal.impact.beforeWordCount.toLocaleString()} →{" "}
                {refinementProposal.impact.afterWordCount.toLocaleString()} words · reading level{" "}
                {readingLevelBand(refinementProposal.impact.beforeGrade)} →{" "}
                {readingLevelBand(refinementProposal.impact.afterGrade)}
              </p>

              {refinementProposal.impact.preserved.length > 0 && (
                <ul className="story-review-refinement-preserved">
                  {refinementProposal.impact.preserved.map((check) => (
                    <li key={check.term} className={check.preserved ? "preserved" : "dropped"}>
                      <span aria-hidden="true">{check.preserved ? "✓" : "⚠"}</span> {check.term}
                      {!check.preserved && " -- not found in the refined version"}
                    </li>
                  ))}
                </ul>
              )}

              {refinementProposal.rationale && (
                <p className="story-review-refinement-rationale">
                  <span aria-hidden="true">💡</span> {refinementProposal.rationale}
                </p>
              )}
            </div>
          </div>
        )}
      </Dialog>

      {/* v4.17.0 -- "Check Canon and mathematical accuracy." Advisory
          only (see storyReview.ts's `buildCanonAccuracyCheckBrief()`
          doc comment) -- one real editorial finding per chapter, never
          a fabricated pass/fail check, and it never rewrites anything. */}
      <Dialog
        open={canonCheckReport !== null}
        title="Canon & Mathematical Accuracy Check"
        description="Advisory only -- one editor's read per chapter, not a certified accuracy verification."
        onClose={() => setCanonCheckReport(null)}
        width="large"
        footer={
          <Button onClick={() => setCanonCheckReport(null)}>Close</Button>
        }
      >
        {canonCheckReport && (
          <ul className="story-review-canon-check-list">
            {canonCheckReport.map((finding) => (
              <li key={finding.chapterIndex}>
                <p className="story-review-canon-check-chapter">{finding.chapterTitle}</p>
                <p className="story-review-canon-check-finding">{finding.finding}</p>
              </li>
            ))}
          </ul>
        )}
      </Dialog>
    </div>
  );
}
