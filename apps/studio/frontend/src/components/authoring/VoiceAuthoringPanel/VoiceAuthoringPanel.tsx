import { useEffect, useState } from "react";

import type { CanonEntity } from "../../../api";

import {
  approveTake,
  createVoiceLine,
  generateVoiceAudio,
  getVoiceBlock,
  getVoiceLine,
  publishTake,
  rejectTake,
  updateVoiceBlock,
  updateVoiceLine,
} from "../../../api/voice-authoring";

import type {
  VoiceBlock,
  VoiceLineDetail,
} from "../../../api/voice-authoring";

import { mediaUrl } from "../../../api/media";

import { Badge, Button, Card, FormField, TextArea, TextInput } from "../../ui";
import type { BadgeTone } from "../../ui";

import "./VoiceAuthoringPanel.css";

interface VoiceAuthoringPanelProps {
  character: CanonEntity;
  voiceLines: CanonEntity[];
  onChanged: () => void;
}

const EMPTY_VOICE_BLOCK: VoiceBlock = {
  archetype: "",
  age_impression: "",
  energy: "",
  pace: "",
  warmth: "",
  signature_line: "",
  pronunciation_notes: [],
  sample_script: "",
};

function statusTone(status: string): BadgeTone {
  if (status === "approved") return "success";
  if (status === "rejected") return "danger";
  return "warning";
}

/**
 * v0.65.0 -- "Canon Authoring Studio". Closes the Voice half of the
 * loop `VOICE_GENERATION_PIPELINE.md` (v0.64.0) left CLI-only:
 * Author -> Generate -> Review -> Approve -> Compile -> Experience,
 * now reachable from Character Studio. Every mutation here calls the
 * same `/api/voice-authoring` endpoints that wrap
 * `numeria_forge.voice.pipeline` directly, so Studio and `forge
 * voice` can never disagree about what "approved" or "published"
 * means.
 */
export default function VoiceAuthoringPanel({
  character,
  voiceLines,
  onChanged,
}: VoiceAuthoringPanelProps) {
  const [voiceBlock, setVoiceBlock] = useState<VoiceBlock>(EMPTY_VOICE_BLOCK);
  const [blockBusy, setBlockBusy] = useState(false);
  const [blockError, setBlockError] = useState("");

  const [selectedLineId, setSelectedLineId] = useState<string | null>(
    voiceLines[0]?.id ?? null,
  );
  const [lineDetail, setLineDetail] = useState<VoiceLineDetail | null>(null);
  const [lineBusy, setLineBusy] = useState(false);
  const [lineError, setLineError] = useState("");

  const [newScript, setNewScript] = useState("");
  const [newFallback, setNewFallback] = useState("");
  const [creatingLine, setCreatingLine] = useState(false);

  const [takeBusyId, setTakeBusyId] = useState<string | null>(null);
  const [compareTakeId, setCompareTakeId] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;

    getVoiceBlock(character.id)
      .then((block) => {
        if (!cancelled) setVoiceBlock(block);
      })
      .catch(() => {
        if (!cancelled) setVoiceBlock(EMPTY_VOICE_BLOCK);
      });

    return () => {
      cancelled = true;
    };
  }, [character.id]);

  useEffect(() => {
    setSelectedLineId(voiceLines[0]?.id ?? null);
  }, [character.id, voiceLines]);

  useEffect(() => {
    setCompareTakeId(null);

    if (!selectedLineId) {
      setLineDetail(null);
      return;
    }

    let cancelled = false;

    getVoiceLine(selectedLineId)
      .then((detail) => {
        if (!cancelled) setLineDetail(detail);
      })
      .catch((error: unknown) => {
        if (!cancelled) {
          setLineError(
            error instanceof Error ? error.message : "Failed to load line.",
          );
        }
      });

    return () => {
      cancelled = true;
    };
  }, [selectedLineId]);

  async function refreshSelectedLine() {
    if (!selectedLineId) return;
    const detail = await getVoiceLine(selectedLineId);
    setLineDetail(detail);
  }

  async function handleSaveVoiceBlock() {
    setBlockBusy(true);
    setBlockError("");

    try {
      const saved = await updateVoiceBlock(character.id, voiceBlock);
      setVoiceBlock(saved);
      onChanged();
    } catch (error) {
      setBlockError(
        error instanceof Error ? error.message : "Failed to save voice block.",
      );
    } finally {
      setBlockBusy(false);
    }
  }

  async function handleCreateVoiceLine() {
    if (!newScript.trim() || !newFallback.trim()) return;

    setCreatingLine(true);
    setLineError("");

    try {
      const published = await createVoiceLine({
        character_id: character.id,
        script: newScript,
        fallback_text: newFallback,
      });

      setNewScript("");
      setNewFallback("");
      setSelectedLineId(published.id);
      onChanged();
    } catch (error) {
      setLineError(
        error instanceof Error ? error.message : "Failed to create VoiceLine.",
      );
    } finally {
      setCreatingLine(false);
    }
  }

  async function handleSaveLineFields() {
    if (!lineDetail) return;

    setLineBusy(true);
    setLineError("");

    try {
      const updated = await updateVoiceLine(lineDetail.id, {
        script: lineDetail.script,
        fallback_text: lineDetail.fallback_text,
        notes: lineDetail.notes,
      });
      setLineDetail(updated);
      onChanged();
    } catch (error) {
      setLineError(
        error instanceof Error ? error.message : "Failed to save VoiceLine.",
      );
    } finally {
      setLineBusy(false);
    }
  }

  async function handleToggleLineSlot() {
    if (!lineDetail) return;

    setLineBusy(true);
    setLineError("");

    try {
      const updated = await updateVoiceLine(lineDetail.id, {
        line_slot: !lineDetail.line_slot,
      });
      setLineDetail(updated);
      onChanged();
    } catch (error) {
      setLineError(
        error instanceof Error ? error.message : "Failed to update line slot.",
      );
    } finally {
      setLineBusy(false);
    }
  }

  async function handleGenerate() {
    if (!lineDetail) return;

    setLineBusy(true);
    setLineError("");

    try {
      await generateVoiceAudio(lineDetail.id);
      await refreshSelectedLine();
      onChanged();
    } catch (error) {
      setLineError(
        error instanceof Error ? error.message : "Failed to generate audio.",
      );
    } finally {
      setLineBusy(false);
    }
  }

  async function handleTakeAction(
    takeId: string,
    action: "approve" | "reject" | "publish",
  ) {
    setTakeBusyId(takeId);
    setLineError("");

    try {
      if (action === "approve") await approveTake(takeId);
      else if (action === "reject") await rejectTake(takeId, "Rejected in Studio.");
      else await publishTake(takeId);

      await refreshSelectedLine();
      onChanged();
    } catch (error) {
      setLineError(
        error instanceof Error ? error.message : `Failed to ${action} take.`,
      );
    } finally {
      setTakeBusyId(null);
    }
  }

  return (
    <Card
      title="Author Voice"
      description={`${character.name}'s voice identity and generated audio takes.`}
      className="voice-authoring-panel"
    >
      <section className="voice-authoring-section">
        <h4>Voice Identity</h4>

        <div className="voice-authoring-grid">
          <FormField label="Archetype">
            <TextInput
              value={voiceBlock.archetype}
              onChange={(event) =>
                setVoiceBlock({ ...voiceBlock, archetype: event.target.value })
              }
            />
          </FormField>

          <FormField label="Age Impression">
            <TextInput
              value={voiceBlock.age_impression}
              onChange={(event) =>
                setVoiceBlock({
                  ...voiceBlock,
                  age_impression: event.target.value,
                })
              }
            />
          </FormField>

          <FormField label="Energy">
            <TextInput
              value={voiceBlock.energy}
              onChange={(event) =>
                setVoiceBlock({ ...voiceBlock, energy: event.target.value })
              }
            />
          </FormField>

          <FormField label="Pace">
            <TextInput
              value={voiceBlock.pace}
              onChange={(event) =>
                setVoiceBlock({ ...voiceBlock, pace: event.target.value })
              }
            />
          </FormField>

          <FormField label="Warmth">
            <TextInput
              value={voiceBlock.warmth}
              onChange={(event) =>
                setVoiceBlock({ ...voiceBlock, warmth: event.target.value })
              }
            />
          </FormField>

          <FormField label="Signature Line">
            <TextInput
              value={voiceBlock.signature_line}
              onChange={(event) =>
                setVoiceBlock({
                  ...voiceBlock,
                  signature_line: event.target.value,
                })
              }
            />
          </FormField>
        </div>

        <FormField label="Sample Script">
          <TextArea
            rows={3}
            value={voiceBlock.sample_script}
            onChange={(event) =>
              setVoiceBlock({ ...voiceBlock, sample_script: event.target.value })
            }
          />
        </FormField>

        {blockError && <p className="voice-authoring-error">{blockError}</p>}

        <Button requires="canon.write" onClick={handleSaveVoiceBlock} disabled={blockBusy}>
          {blockBusy ? "Saving..." : "Save Voice Identity"}
        </Button>
      </section>

      <section className="voice-authoring-section">
        <h4>Voice Lines</h4>

        <div className="voice-authoring-line-list">
          {voiceLines.map((line) => (
            <button
              key={line.id}
              type="button"
              className={
                "voice-authoring-line-chip" +
                (selectedLineId === line.id ? " active" : "")
              }
              onClick={() => setSelectedLineId(line.id)}
            >
              {line.name}
            </button>
          ))}
        </div>

        <div className="voice-authoring-grid">
          <FormField label="New Line Script">
            <TextArea
              rows={2}
              value={newScript}
              onChange={(event) => setNewScript(event.target.value)}
            />
          </FormField>

          <FormField label="New Line Fallback Text">
            <TextArea
              rows={2}
              value={newFallback}
              onChange={(event) => setNewFallback(event.target.value)}
            />
          </FormField>
        </div>

        <Button requires="canon.write"
          onClick={handleCreateVoiceLine}
          disabled={creatingLine || !newScript.trim() || !newFallback.trim()}
        >
          {creatingLine ? "Creating..." : "+ New Voice Line"}
        </Button>
      </section>

      {lineDetail && (
        <section className="voice-authoring-section">
          <h4>
            {lineDetail.name}{" "}
            <Badge tone={statusTone(lineDetail.approval_status)}>
              {lineDetail.approval_status}
            </Badge>{" "}
            {lineDetail.line_slot && <Badge tone="brand">Line Slot</Badge>}
          </h4>

          {lineDetail.published_take_id ? (
            <div className="voice-authoring-published-preview">
              <strong>Play published voice</strong>
              <audio
                key={lineDetail.published_take_id}
                controls
                src={mediaUrl("voice-line", lineDetail.id)}
              />
            </div>
          ) : (
            <p className="voice-authoring-published-preview-empty">
              No published take yet -- publish an approved take below to hear
              this line's live voice.
            </p>
          )}

          <FormField label="Script">
            <TextArea
              rows={2}
              value={lineDetail.script}
              onChange={(event) =>
                setLineDetail({ ...lineDetail, script: event.target.value })
              }
            />
          </FormField>

          <FormField label="Fallback Text">
            <TextArea
              rows={2}
              value={lineDetail.fallback_text}
              onChange={(event) =>
                setLineDetail({
                  ...lineDetail,
                  fallback_text: event.target.value,
                })
              }
            />
          </FormField>

          <FormField label="Notes">
            <TextArea
              rows={2}
              value={lineDetail.notes}
              onChange={(event) =>
                setLineDetail({ ...lineDetail, notes: event.target.value })
              }
            />
          </FormField>

          {lineError && <p className="voice-authoring-error">{lineError}</p>}

          <div className="voice-authoring-take-actions">
            <Button requires="canon.write" onClick={handleSaveLineFields} disabled={lineBusy}>
              Save Fields
            </Button>
            <Button requires="canon.write"
              variant="secondary"
              onClick={handleToggleLineSlot}
              disabled={lineBusy}
            >
              {lineDetail.line_slot ? "Unset Line Slot" : "Select as Line Slot"}
            </Button>
            <Button requires="media.generate" variant="secondary" onClick={handleGenerate} disabled={lineBusy}>
              Generate Audio
            </Button>
          </div>

          {lineDetail.provenance &&
            Object.keys(lineDetail.provenance).length > 0 && (
              <div className="voice-authoring-provenance">
                <h4>Provenance</h4>
                <dl>
                  {Object.entries(lineDetail.provenance).map(([key, value]) => (
                    <div key={key} style={{ display: "contents" }}>
                      <dt>{key}</dt>
                      <dd>{String(value ?? "")}</dd>
                    </div>
                  ))}
                </dl>
              </div>
            )}

          <div>
            <h4>Generated Takes</h4>

            {lineDetail.takes.length === 0 && (
              <p>No takes generated yet.</p>
            )}

            {lineDetail.takes.map((take, takeIndex) => {
              const previousTake =
                takeIndex > 0 ? lineDetail.takes[takeIndex - 1] : null;
              const isComparing = compareTakeId === take.id;

              return (
                <div key={take.id} className="voice-authoring-take">
                  <div className="voice-authoring-take-header">
                    <strong>{take.id}</strong>
                    <div>
                      <Badge tone={statusTone(take.approval_status)}>
                        {take.approval_status}
                      </Badge>{" "}
                      {take.published && <Badge tone="brand">Published</Badge>}
                    </div>
                  </div>

                  <small>
                    {String(take.audio.duration_seconds ?? "")}s --{" "}
                    {take.validation.passed ? "validation passed" : "validation failed"}
                  </small>

                  <div className="voice-authoring-take-preview">
                    <span>Play generated take</span>
                    <audio controls src={mediaUrl("voice-take", take.id)} />
                  </div>

                  {previousTake && (
                    <div className="voice-authoring-take-actions">
                      <Button
                        variant="secondary"
                        onClick={() =>
                          setCompareTakeId(isComparing ? null : take.id)
                        }
                      >
                        {isComparing
                          ? "Hide Comparison"
                          : `Compare with ${previousTake.id}`}
                      </Button>
                    </div>
                  )}

                  {previousTake && isComparing && (
                    <div className="voice-authoring-take-compare">
                      <div>
                        <span>{previousTake.id} (previous)</span>
                        <audio
                          controls
                          src={mediaUrl("voice-take", previousTake.id)}
                        />
                      </div>
                      <div>
                        <span>{take.id} (this take)</span>
                        <audio controls src={mediaUrl("voice-take", take.id)} />
                      </div>
                    </div>
                  )}

                  <div className="voice-authoring-take-actions">
                    <Button requires="media.approve"
                      variant="secondary"
                      disabled={takeBusyId === take.id || take.approval_status === "approved"}
                      onClick={() => handleTakeAction(take.id, "approve")}
                    >
                      Approve
                    </Button>
                    <Button requires="media.approve"
                      variant="secondary"
                      disabled={takeBusyId === take.id}
                      onClick={() => handleTakeAction(take.id, "reject")}
                    >
                      Reject
                    </Button>
                    <Button requires="media.publish"
                      disabled={
                        takeBusyId === take.id ||
                        take.approval_status !== "approved" ||
                        take.published
                      }
                      onClick={() => handleTakeAction(take.id, "publish")}
                    >
                      Publish
                    </Button>
                  </div>
                </div>
              );
            })}
          </div>
        </section>
      )}
    </Card>
  );
}
