import { useMemo, useRef, useState } from "react";
import type { MouseEvent as ReactMouseEvent } from "react";

import { generateAiDraft, getAiStatus } from "../../../../../../api/ai";
import type { StoryArchitectSceneDraft } from "../../../../../../api/storyArchitect";
import { Badge, Button, Dialog, StatusMessage } from "../../../../../../components/ui";
import {
  buildBookConsistencyChecklist,
  buildEditorNoteBrief,
  buildFirstDraftBrief,
  buildManuscript,
  buildSelectionRewriteBrief,
  computeStoryReviewScores,
  draftVersionLabel,
  manuscriptTotalWords,
  nextDiffId,
  REVIEW_REWRITE_ACTIONS,
  REVIEW_REWRITE_LABEL,
  scenesNeedingFirstDraft,
  storyScoreStars,
} from "../../storyReview";
import type {
  FirstDraftContext,
  ManuscriptChapter,
  ReviewRewriteAction,
  RewriteDiffEntry,
} from "../../storyReview";
import { estimateReadingMinutes } from "../../storyJourney";

import "./StoryReviewStudio.css";

interface StoryReviewStudioProps {
  scenes: StoryArchitectSceneDraft[];
  title: string;
  heroId: string;
  heroName: string;
  conceptName: string;
  learningGoal: string;
  targetAgeMin: number;
  targetAgeMax: number;
  targetAgeLabel: string;
  draftVersion: number;
  onClose: () => void;
  onUpdateSceneDraft: (sceneIndex: number, nextDraftText: string) => void;
  onApprove: () => void;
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
  learningGoal,
  targetAgeMin,
  targetAgeMax,
  targetAgeLabel,
  draftVersion,
  onClose,
  onUpdateSceneDraft,
  onApprove,
}: StoryReviewStudioProps) {
  const manuscriptRef = useRef<HTMLDivElement>(null);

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

  const [selectionMenu, setSelectionMenu] = useState<SelectionMenuState | null>(null);
  const [rewriteBusy, setRewriteBusy] = useState<ReviewRewriteAction | null>(null);
  const [rewriteError, setRewriteError] = useState("");
  const [pendingDiff, setPendingDiff] = useState<RewriteDiffEntry | null>(null);
  const [acceptedDiffs, setAcceptedDiffs] = useState<RewriteDiffEntry[]>([]);

  const [editorNotes, setEditorNotes] = useState<Record<number, EditorNoteState>>({});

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

  return (
    <div className="story-review-overlay" role="dialog" aria-modal="true" aria-label="Story Review Studio">
      <div className="story-review-studio">
        <div className="story-review-topbar">
          <div className="story-review-topbar-left">
            <span className="story-review-eyebrow">STORY REVIEW STUDIO</span>
            <span className="story-review-version">{draftVersionLabel(draftVersion, false)}</span>
          </div>
          <div className="story-review-filmstrip">
            {chapters.map((chapter) => (
              <button
                key={chapter.index}
                type="button"
                className="story-review-filmstrip-item"
                onClick={() => scrollToChapter(chapter.index)}
              >
                {chapter.chapterNumber}
              </button>
            ))}
          </div>
          <Button variant="ghost" onClick={onClose}>
            Close
          </Button>
        </div>

        <div className="story-review-body">
          <div className="story-review-manuscript" ref={manuscriptRef} onMouseUp={handleManuscriptMouseUp}>
            <div className="story-review-titlepage">
              <h1>{title || "Untitled Story"}</h1>
              <p className="story-review-titlepage-byline">Generated by Story Architect</p>
              <p className="story-review-titlepage-meta">
                {chapters.length} scene{chapters.length === 1 ? "" : "s"} · {totalWords.toLocaleString()} words · ~{readingMinutes} min read
              </p>
            </div>

            {emptyDraftIndices.length > 0 && (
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
                    {!chapter.hasDraft && (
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

                  <button
                    type="button"
                    className="story-review-editor-note-trigger"
                    onClick={() => handleEditorNote(chapter)}
                    disabled={noteState?.loading}
                  >
                    {noteState?.loading ? "Asking the editor…" : "💡 Ask the Editor about this chapter"}
                  </button>
                </section>
              );
            })}
          </div>

          <aside className="story-review-sidebar">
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
                    <li key={diff.id}>
                      {REVIEW_REWRITE_LABEL[diff.action]} -- {diff.sceneTitle}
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
    </div>
  );
}
