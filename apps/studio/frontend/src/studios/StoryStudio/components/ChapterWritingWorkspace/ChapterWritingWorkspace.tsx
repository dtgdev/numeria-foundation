/** v4.38.0 -- "Contextual Writing Workflow": the Chapter Writing
 * Workspace for EXISTING scenes. Once a Book and its chapter
 * structure exist, planning is done -- the creator lands here, in the
 * exact chapter, with every governed fact already loaded. No Story
 * Vision, no hero selection, no blueprint regeneration. Structural
 * change is a separate, explicit action ("Revise Story Structure").
 *
 * Writing takes center stage: the manuscript editor is the primary
 * surface; Canon context (hook, beats, participants, setting,
 * learning block) sits in a supporting rail. Saves are targeted
 * (Scene.draft only, via the v4.35 validate-before-write endpoint);
 * Draft with AI reuses the same assist contract -- grounded in the
 * scene's real Canon context, labeled as a proposal, editable, and
 * never Canon until the creator saves. */

import { useEffect, useMemo, useState } from "react";

import type { CanonEntity } from "../../../../api";
import { assistSceneField } from "../../../../api/sceneContext";
import DraftStatus from "../../../../drafts/DraftStatus";
import { useDraftLane } from "../../../../drafts/useDraftLane";

import { Badge, Button } from "../../../../components/ui";

import {
  resolveBookChapters,
} from "../../../../workflow/writingTarget";
import { resolveCharacterPresence } from "../../../CharacterStudio/characterProfile";
import { resolveLocationProfile } from "../../../WorldStudio/locationAtlas";
import { rememberWritingScene } from "../../writingSession";

import "./ChapterWritingWorkspace.css";

function readText(value: unknown): string {
  return typeof value === "string" ? value : "";
}

function pointerId(value: unknown): string | null {
  if (value && typeof value === "object") {
    const id = (value as { id?: unknown }).id;
    return typeof id === "string" && id ? id : null;
  }
  return null;
}

function stringList(value: unknown): string[] {
  return Array.isArray(value)
    ? value.filter((item): item is string => typeof item === "string")
    : [];
}

function wordCount(text: string): number {
  const trimmed = text.trim();
  return trimmed ? trimmed.split(/\s+/).length : 0;
}

export default function ChapterWritingWorkspace({
  book,
  scene,
  entities,
  onNavigateChapter,
  onReviseStructure,
  onClose,
  onSaved,
}: {
  book: CanonEntity;
  scene: CanonEntity;
  entities: CanonEntity[];
  onNavigateChapter: (sceneId: string) => void;
  onReviseStructure: () => void;
  onClose: () => void;
  onSaved: () => void;
}) {
  const chapters = useMemo(
    () => resolveBookChapters(book, entities),
    [book, entities],
  );
  const chapterIndex = chapters.findIndex(
    (chapter) => chapter.id === scene.id,
  );
  const previous = chapterIndex > 0 ? chapters[chapterIndex - 1] : null;
  const next =
    chapterIndex >= 0 && chapterIndex < chapters.length - 1
      ? chapters[chapterIndex + 1]
      : null;

  const savedDraft = readText(scene.data.draft);
  const [draft, setDraft] = useState(savedDraft);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState("");
  const [savedFlash, setSavedFlash] = useState(false);
  const [aiBusy, setAiBusy] = useState(false);
  const [aiProposal, setAiProposal] = useState<{
    text: string;
    basedOn: string[];
    model: string | null;
  } | null>(null);
  const [aiError, setAiError] = useState("");

  useEffect(() => {
    setDraft(readText(scene.data.draft));
    setSaveError("");
    setAiProposal(null);
    setAiError("");
    rememberWritingScene(scene.id);
  }, [scene]);

  const dirty = draft !== savedDraft;

  // Studio Draft Lane (Release 1): the manuscript is an edit draft of this
  // scene's `draft` field, kept on this device and synced; "Save to Canon"
  // promotes it.
  const lane = useDraftLane<{ field: "draft"; value: string }>({
    kind: "scene-context",
    scope: `scene-context:${scene.id}:draft`,
    targetId: scene.id,
    enabled: true,
    title: () => `${book.name} · ${scene.name}`,
    isEmpty: (content) => content.value === savedDraft,
  });
  const { update: updateLaneDraft, restored, ackRestored } = lane;

  useEffect(() => {
    updateLaneDraft({ field: "draft", value: draft });
  }, [draft, updateLaneDraft]);

  useEffect(() => {
    if (!restored) return;
    setDraft(restored.value);
    ackRestored();
  }, [restored, ackRestored]);

  function guardedNavigate(action: () => void) {
    // Typed text is kept as a draft, so leaving never loses it. Only ask
    // when this browser can't keep drafts.
    if (
      !dirty ||
      lane.status.kind !== "unavailable" ||
      window.confirm(
        "This browser can't keep drafts, so your unsaved changes in this chapter would be lost. Leave anyway?",
      )
    ) {
      action();
    }
  }

  async function save() {
    setSaving(true);
    setSaveError("");
    try {
      await lane.promote({ field: "draft", value: draft });
      lane.finish();
      setSavedFlash(true);
      window.setTimeout(() => setSavedFlash(false), 2500);
      onSaved();
    } catch (exc) {
      setSaveError(
        exc instanceof Error ? exc.message : "Save failed.",
      );
    } finally {
      setSaving(false);
    }
  }

  async function draftWithAi() {
    setAiBusy(true);
    setAiError("");
    try {
      const response = await assistSceneField(scene.id, "draft");
      setAiProposal({
        text:
          typeof response.suggestion === "string"
            ? response.suggestion
            : "",
        basedOn: response.based_on,
        model: response.model,
      });
    } catch (exc) {
      setAiError(
        exc instanceof Error ? exc.message : "Drafting failed.",
      );
    } finally {
      setAiBusy(false);
    }
  }

  // Governed context rail facts.
  const participants = stringList(scene.data.participants)
    .map((id) => entities.find((entity) => entity.id === id))
    .filter((entity): entity is CanonEntity => Boolean(entity));
  const locationId = pointerId(scene.data.location);
  const location = locationId
    ? entities.find((entity) => entity.id === locationId) ?? null
    : null;
  const locationProfile = location
    ? resolveLocationProfile(location)
    : null;
  const learning =
    scene.data.learning && typeof scene.data.learning === "object"
      ? (scene.data.learning as Record<string, unknown>)
      : null;
  const bookTitle =
    readText(book.data.title) || book.name;
  const storyHook = readText(book.data.story_hook);
  const status = savedDraft.trim() ? "Draft" : "Not Started";

  return (
    <div className="chapter-writing">
      <header className="chapter-writing-header">
        <div>
          <p className="chapter-writing-book">{bookTitle}</p>
          <p className="chapter-writing-position">
            Chapter {chapterIndex + 1} of {chapters.length}
          </p>
          <h2>{scene.name}</h2>
        </div>
        <div className="chapter-writing-header-actions">
          <Badge tone={status === "Draft" ? "creative" : "neutral"}>
            {status}
          </Badge>
          <Button variant="secondary" onClick={onReviseStructure}>
            Revise Story Structure
          </Button>
          <Button
            variant="secondary"
            onClick={() => guardedNavigate(onClose)}
          >
            Close
          </Button>
        </div>
      </header>

      <div className="chapter-writing-body">
        <section className="chapter-writing-editor">
          <textarea
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            placeholder="Write this chapter's manuscript here..."
            aria-label={`Manuscript for ${scene.name}`}
          />

          <div className="chapter-writing-editor-bar">
            <span>
              {wordCount(draft).toLocaleString()} words
              {savedFlash && (
                <em className="chapter-writing-saved"> · Saved ✓</em>
              )}
              {dirty && !savedFlash && (
                <em className="chapter-writing-dirty">
                  {" "}
                  · Unsaved changes
                </em>
              )}
            </span>
            <span className="chapter-writing-editor-actions">
              <Button
                variant="secondary"
                onClick={() => void draftWithAi()}
                disabled={aiBusy}
              >
                {aiBusy ? "Drafting..." : "Draft with AI"}
              </Button>
              <Button requires="canon.write"
                onClick={() => void save()}
                disabled={saving || !dirty}
              >
                {saving ? "Validating..." : "Save to Canon"}
              </Button>
            </span>
          </div>

          <DraftStatus
            lane={lane}
            onDiscard={() => {
              void lane.discard().then(() => setDraft(savedDraft));
            }}
          />

          {saveError && (
            <p className="chapter-writing-error">{saveError}</p>
          )}
          {aiError && (
            <p className="chapter-writing-error">{aiError}</p>
          )}

          {aiProposal && (
            <div className="chapter-writing-proposal">
              <div className="chapter-writing-proposal-head">
                <span>
                  AI suggestion -- not Canon until you insert and save
                </span>
                {aiProposal.model && <small>{aiProposal.model}</small>}
              </div>
              <textarea
                value={aiProposal.text}
                rows={8}
                onChange={(event) =>
                  setAiProposal({
                    ...aiProposal,
                    text: event.target.value,
                  })
                }
              />
              {aiProposal.basedOn.length > 0 && (
                <p className="chapter-writing-proposal-basis">
                  Based on: {aiProposal.basedOn.join(" · ")}
                </p>
              )}
              <div className="chapter-writing-proposal-actions">
                <Button
                  onClick={() => {
                    setDraft(
                      draft.trim()
                        ? `${draft.trimEnd()}\n\n${aiProposal.text}`
                        : aiProposal.text,
                    );
                    setAiProposal(null);
                  }}
                >
                  Insert into Manuscript
                </Button>
                <Button
                  variant="secondary"
                  onClick={() => setAiProposal(null)}
                >
                  Discard
                </Button>
              </div>
            </div>
          )}

          <nav className="chapter-writing-nav">
            <button
              type="button"
              disabled={!previous}
              onClick={() =>
                previous &&
                guardedNavigate(() => onNavigateChapter(previous.id))
              }
            >
              ← {previous ? previous.name : "Previous Chapter"}
            </button>
            <span>
              Chapter {chapterIndex + 1} of {chapters.length}
            </span>
            <button
              type="button"
              disabled={!next}
              onClick={() =>
                next &&
                guardedNavigate(() => onNavigateChapter(next.id))
              }
            >
              {next ? next.name : "Next Chapter"} →
            </button>
          </nav>
        </section>

        <aside className="chapter-writing-context">
          <p className="chapter-writing-context-label">
            Canon Context
          </p>

          {storyHook && (
            <div className="chapter-writing-context-block">
              <strong>Story hook</strong>
              <p>{storyHook}</p>
            </div>
          )}

          {readText(scene.data.summary) && (
            <div className="chapter-writing-context-block">
              <strong>Synopsis</strong>
              <p>{readText(scene.data.summary)}</p>
            </div>
          )}

          {(readText(scene.data.narrative_beat) ||
            readText(scene.data.emotional_beat)) && (
            <div className="chapter-writing-context-block">
              <strong>Beats</strong>
              {readText(scene.data.narrative_beat) && (
                <p>
                  Narrative:{" "}
                  {readText(scene.data.narrative_beat).replaceAll(
                    "_",
                    " ",
                  )}
                </p>
              )}
              {readText(scene.data.emotional_beat) && (
                <p>Emotional: {readText(scene.data.emotional_beat)}</p>
              )}
            </div>
          )}

          {participants.length > 0 && (
            <div className="chapter-writing-context-block">
              <strong>Characters</strong>
              {participants.map((hero) => {
                const presence = resolveCharacterPresence(hero);
                return (
                  <p key={hero.id}>
                    {hero.name}
                    {presence?.signaturePhrase && (
                      <em> — “{presence.signaturePhrase}”</em>
                    )}
                  </p>
                );
              })}
            </div>
          )}

          {location && (
            <div className="chapter-writing-context-block">
              <strong>Setting</strong>
              <p>
                {location.name}
                {locationProfile?.landmarkName && (
                  <em> — {locationProfile.landmarkName}</em>
                )}
              </p>
            </div>
          )}

          {learning && (
            <div className="chapter-writing-context-block">
              <strong>Learning</strong>
              {readText(learning.mathematical_focus) && (
                <p>{readText(learning.mathematical_focus)}</p>
              )}
              {readText(learning.learning_objective) && (
                <p>{readText(learning.learning_objective)}</p>
              )}
            </div>
          )}
        </aside>
      </div>
    </div>
  );
}
