import { useEffect, useState } from "react";

import { Badge, Button, StatusMessage } from "../../components/ui";

import { mediaUrl } from "../../api/media";
import {
  approveArtworkTake,
  generateForSceneTarget,
  getSceneIllustrationBrief,
  publishArtworkTake,
  uploadArtworkTake,
} from "../../api/artwork-authoring";
import type {
  ArtworkPreview,
  SceneIllustrationBriefResponse,
  SceneParticipant,
} from "../../api/artwork-authoring";

import type { BookChapter, ChapterIntelligence } from "./bookExperience";

import "./IllustrationProductionScreen.css";
import useWriteAccess from "../../hooks/useWriteAccess";

type Stage =
  | "loading"
  | "brief"
  | "working"
  | "draft"
  | "publishing"
  | "success"
  | "error";

interface IllustrationProductionScreenProps {
  bookTitle: string;
  chapter: BookChapter;
  chapterIntel: ChapterIntelligence | undefined;
  /** The next chapter still missing an illustration, for the
   * post-approval "Next: Illustrate Chapter N+1" hand-off -- null
   * once this was the last one. */
  nextChapter: BookChapter | null;
  /** What the Production Workflow Card would recommend next once
   * every chapter is illustrated ("🎓 Complete Learning for Chapter
   * 2", etc). Only shown when `nextChapter` is null -- real text
   * computed by the caller from the same milestone data the card
   * itself uses, never invented here. */
  nextOverallSuggestion: string | null;
  onClose: () => void;
  /** Called once a take has actually been approved + published, so
   * the caller can refresh the shared entity list (the same
   * `refreshStudio()` hand-off `ArtworkGenerationPanel.tsx` uses). */
  onPublished: () => void;
  onContinueToChapter: (chapter: BookChapter) => void;
}

/** v5.2.0 -- "Production Workflow Card". The "one simple production
 * screen" the redesign asks for: Illustration Brief -> Generate/
 * Upload -> Draft -> Regenerate/Approve -> done, entirely inside
 * Book Studio. Reuses the exact Scene Illustration Generation API
 * (`getSceneIllustrationBrief`/`generateForSceneTarget`/
 * `approveArtworkTake`/`publishArtworkTake`/`uploadArtworkTake`,
 * v1.6.6/v1.9.2) `ArtworkGenerationPanel.tsx` already calls for the
 * same underlying operation -- the production architecture (Artwork
 * record, ArtworkTake, SceneArtwork slot, approve-then-publish) is
 * unchanged underneath. Only the presentation is new: no "Artwork",
 * "Take," or "Portrait Slot" vocabulary anywhere in this component,
 * no navigation to Artwork Studio, no re-choosing the Scene or the
 * Book -- this screen already knows both, because Book Studio handed
 * them to it. Approve here performs the real two-step
 * approve-then-publish sequence behind one button, matching the
 * mockup's single [Approve]. */
/** v5.5.0 -- "Creative Continuity & Production Confidence". The same
 * draft/approved/published distinction `ArtworkPreview` already
 * carries on the wire (`approval_status` + `published`), collapsed
 * to one label so a producer never has to reason about the two
 * fields separately. Null when there is no current take at all --
 * the Brief stage's own empty state already covers that. */
function describeArtworkStatus(
  preview: ArtworkPreview | null,
): { label: string; tone: "success" | "warning" | "neutral" | "danger" } | null {
  if (!preview) return null;
  if (preview.published) return { label: "Published", tone: "success" };
  if (preview.approval_status === "approved") {
    return { label: "Approved -- ready to publish", tone: "warning" };
  }
  if (preview.approval_status === "rejected") {
    return { label: "Needs changes", tone: "danger" };
  }
  return { label: "Draft -- not yet approved", tone: "neutral" };
}

/** v5.5.0 -- "Creative Continuity & Production Confidence". The
 * automatic reference carry-through (`SceneParticipant.reference_
 * set_id`/`reference_take_id`, v1.17.0's "Visual Reference-Driven
 * Scene Generation") already happens on generation regardless of
 * this screen -- the pipeline resolves it server-side. What was
 * actually missing was trust: the Brief stage showed it once, then
 * it vanished for the rest of the flow, so a producer approving or
 * publishing a take had no visible confirmation faces/clothing were
 * actually anchored to canon. This strip renders the same
 * participant list persistently across every stage instead. */
function VisualReferenceStrip({
  participants,
}: {
  participants: SceneParticipant[];
}) {
  if (participants.length === 0) return null;

  return (
    <div className="illustration-reference-strip">
      <span className="illustration-reference-strip-label">
        Visual references
      </span>
      <ul>
        {participants.map((participant) => (
          <li key={participant.id}>
            {participant.reference_take_id ? (
              <img
                src={mediaUrl("artwork-take", participant.reference_take_id)}
                alt={`${participant.name} reference`}
              />
            ) : (
              <span className="illustration-reference-strip-missing">○</span>
            )}
            <span>{participant.name}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

export default function IllustrationProductionScreen({
  bookTitle,
  chapter,
  chapterIntel,
  nextChapter,
  nextOverallSuggestion,
  onClose,
  onPublished,
  onContinueToChapter,
}: IllustrationProductionScreenProps) {
  const [stage, setStage] = useState<Stage>("loading");
  const writeAccess = useWriteAccess(); // C3
  const [brief, setBrief] = useState<SceneIllustrationBriefResponse | null>(
    null,
  );
  const [error, setError] = useState<string | null>(null);
  const [takeId, setTakeId] = useState<string | null>(null);
  const [imageUrl, setImageUrl] = useState<string | null>(null);

  const sceneArtworkId = chapter.sceneArtworkId;

  useEffect(() => {
    if (!sceneArtworkId) {
      // v5.4.1 -- "Context-Preserving Production Handoff". Now
      // reachable from the primary "Continue Creating" CTA (the
      // ladder fix that made `resolveNextStep()` correctly flag
      // chapters with no Artwork slot at all as needing
      // illustration), so this is no longer a rare edge case -- it's
      // the expected first stop for a freshly-drafted book. The copy
      // and tone (rendered as "info", not "danger", below) say so
      // plainly: nothing is broken, illustration slots are
      // Canon-authored content that hasn't been added for this scene
      // yet.
      setError(
        "This chapter doesn't have an illustration slot set up yet. " +
          "Illustration slots are added during content production -- " +
          "check back once one exists for this scene.",
      );
      setStage("error");
      return;
    }

    let cancelled = false;
    setStage("loading");
    setError(null);

    getSceneIllustrationBrief(sceneArtworkId)
      .then((response) => {
        if (cancelled) return;
        setBrief(response);
        if (response.current_artwork) {
          setTakeId(response.current_artwork.take_id);
          setImageUrl(
            response.current_artwork.published
              ? mediaUrl("artwork", sceneArtworkId)
              : mediaUrl("artwork-take", response.current_artwork.take_id),
          );
          setStage("draft");
        } else {
          setStage("brief");
        }
      })
      .catch((caught) => {
        if (cancelled) return;
        setError(
          caught instanceof Error
            ? caught.message
            : "Could not load this chapter's illustration brief.",
        );
        setStage("error");
      });

    return () => {
      cancelled = true;
    };
  }, [sceneArtworkId]);

  useEffect(() => {
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") onClose();
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [onClose]);

  async function handleGenerate() {
    if (!sceneArtworkId) return;
    setStage("working");
    setError(null);
    try {
      const result = await generateForSceneTarget({
        scene_artwork_id: sceneArtworkId,
      });
      setTakeId(result.take_id);
      setImageUrl(mediaUrl("artwork-take", result.take_id));
      setBrief(result.brief);
      setStage("draft");
    } catch (caught) {
      setError(
        caught instanceof Error ? caught.message : "Generation failed.",
      );
      setStage("brief");
    }
  }

  async function handleUpload(file: File) {
    if (!sceneArtworkId) return;
    setStage("working");
    setError(null);
    try {
      const result = await uploadArtworkTake(sceneArtworkId, file);
      setTakeId(result.take_id);
      setImageUrl(mediaUrl("artwork-take", result.take_id));
      setStage("draft");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Upload failed.");
      setStage("brief");
    }
  }

  async function handleApprove() {
    if (!takeId) return;
    setStage("publishing");
    setError(null);
    try {
      await approveArtworkTake(takeId);
      await publishArtworkTake(takeId);
      onPublished();
      setStage("success");
    } catch (caught) {
      setError(
        caught instanceof Error ? caught.message : "Approval failed.",
      );
      setStage("draft");
    }
  }

  const mood =
    (chapterIntel?.atmosphere?.mood.length
      ? chapterIntel.atmosphere.mood.join(", ")
      : "") || chapter.emotionalBeat;

  const mathIdea = chapterIntel?.learning?.mathematicalFocus ?? "";

  return (
    <div className="illustration-screen" role="dialog" aria-modal="true">
      <div className="illustration-screen-topbar">
        <div className="illustration-screen-topbar-text">
          <strong>{bookTitle}</strong>
          <span>
            Chapter {chapter.number} -- {chapter.title}
          </span>
        </div>
        <button
          type="button"
          className="illustration-screen-close"
          onClick={onClose}
        >
          ✕ Close
        </button>
      </div>

      <div className="illustration-screen-body">
        {stage === "loading" && (
          <StatusMessage tone="info">Loading this chapter…</StatusMessage>
        )}

        {stage === "error" && (
          <StatusMessage tone={sceneArtworkId ? "danger" : "info"}>
            {error ?? "Something went wrong."}
          </StatusMessage>
        )}

        {(stage === "brief" || stage === "working") && brief && (
          <div className="illustration-brief">
            <h2>Illustration Brief</h2>
            <dl>
              <dt>Scene</dt>
              <dd>
                {chapter.summary ||
                  chapter.narrativeBeat ||
                  "No scene description authored yet."}
              </dd>

              <dt>Hero</dt>
              <dd>
                {brief.participants.length === 0
                  ? "No characters assigned to this scene yet."
                  : brief.participants
                      .map(
                        (p) =>
                          `${p.reference_set_id ? "✓" : "○"} ${p.name}${
                            p.reference_set_id
                              ? " reference loaded"
                              : " -- no reference yet"
                          }`,
                      )
                      .join(" · ")}
              </dd>

              <dt>Location</dt>
              <dd>
                {chapterIntel?.locationName
                  ? `✓ ${chapterIntel.locationName}`
                  : "Not set yet"}
              </dd>

              <dt>Mood</dt>
              <dd>{mood || "Not set yet"}</dd>

              <dt>Math idea</dt>
              <dd>{mathIdea || "Not authored yet"}</dd>
            </dl>

            <div className="illustration-brief-actions">
              <Button requires="media.generate"
                onClick={() => void handleGenerate()}
                disabled={stage === "working"}
              >
                {stage === "working" ? "Generating…" : "Generate Illustration"}
              </Button>
              <span className="illustration-brief-or">or</span>
              <label className="illustration-upload-label">
                Upload Illustration
                <input
                  type="file"
                  accept="image/*"
                  {...writeAccess.control("canon.write", stage === "working")}
                  onChange={(event) => {
                    const file = event.target.files?.[0];
                    if (file) void handleUpload(file);
                    event.target.value = "";
                  }}
                />
              </label>
            </div>
          </div>
        )}

        {(stage === "draft" || stage === "publishing") && imageUrl && (
          <div className="illustration-draft">
            <h2>Illustration Draft</h2>
            {(() => {
              const status = describeArtworkStatus(brief?.current_artwork ?? null);
              return status ? (
                <Badge tone={status.tone}>{status.label}</Badge>
              ) : null;
            })()}
            <img src={imageUrl} alt={`Illustration for ${chapter.title}`} />
            {brief && <VisualReferenceStrip participants={brief.participants} />}
            {error && <StatusMessage tone="danger">{error}</StatusMessage>}
            <div className="illustration-draft-actions">
              <Button requires="media.generate"
                variant="secondary"
                onClick={() => void handleGenerate()}
                disabled={stage === "publishing"}
              >
                Regenerate
              </Button>
              <Button requires={["media.approve", "media.publish"]}
                onClick={() => void handleApprove()}
                disabled={stage === "publishing"}
              >
                {stage === "publishing" ? "Approving…" : "Approve"}
              </Button>
            </div>
          </div>
        )}

        {stage === "success" && (
          <div className="illustration-success">
            <h2>✓ Chapter {chapter.number} illustrated</h2>
            <Badge tone="success">Published</Badge>
            {brief && <VisualReferenceStrip participants={brief.participants} />}
            {nextChapter ? (
              <>
                <p className="illustration-success-next">
                  Next: 🎨 Illustrate Chapter {nextChapter.number}
                </p>
                <Button onClick={() => onContinueToChapter(nextChapter)}>
                  Continue
                </Button>
              </>
            ) : nextOverallSuggestion ? (
              <>
                <p className="illustration-success-next">
                  Next: {nextOverallSuggestion}
                </p>
                <Button onClick={onClose}>Continue</Button>
              </>
            ) : (
              <Button onClick={onClose}>Done</Button>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
