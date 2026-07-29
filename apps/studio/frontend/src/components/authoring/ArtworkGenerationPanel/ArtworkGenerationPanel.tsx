import { useEffect, useMemo, useState } from "react";

import {
  ARTWORK_CATEGORIES,
  approveArtworkTake,
  evaluateArtworkTakeQuality,
  generateForTarget,
  getArtwork,
  getCreativeBrief,
  publishArtworkTake,
  rejectArtworkTake,
} from "../../../api/artwork-authoring";
import type {
  ArtworkDetail,
  CreativeBriefResponse,
  ResolvedBibleStatus,
} from "../../../api/artwork-authoring";

import { listCharacters, listScenePlans } from "../../../api/scenePlanning";
import type { CharacterOption, ScenePlanSummary } from "../../../api/scenePlanning";

import { mediaUrl } from "../../../api/media";

import { Badge, Button, Card, FormField } from "../../ui";
import type { BadgeTone } from "../../ui";

import "./ArtworkGenerationPanel.css";

function qualityTone(status: string | undefined): BadgeTone {
  if (status === "PASS") return "success";
  if (status === "WARNING") return "warning";
  if (status === "FAIL") return "danger";
  return "neutral";
}

function statusTone(status: string): BadgeTone {
  if (status === "approved") return "warning";
  if (status === "rejected") return "danger";
  return "brand";
}

function statusLabel(status: string): string {
  if (status === "draft") return "Generated";
  if (status === "approved") return "Approved";
  if (status === "rejected") return "Rejected";
  return status;
}

/** Row of the "Resolved Canon" checklist -- a checkmark (or dash)
 * plus the resolved record's own name/id, never a prompt fragment. */
function CanonRow({
  label,
  status,
}: {
  label: string;
  status: ResolvedBibleStatus;
}) {
  return (
    <div className="artwork-generation-canon-row">
      <span
        className={
          status.resolved
            ? "artwork-generation-canon-check artwork-generation-canon-check-yes"
            : "artwork-generation-canon-check artwork-generation-canon-check-no"
        }
        aria-hidden="true"
      >
        {status.resolved ? "✓" : "–"}
      </span>
      <span className="artwork-generation-canon-label">{label}</span>
      <span className="artwork-generation-canon-value">
        {status.resolved ? status.name : "Not authored yet"}
      </span>
    </div>
  );
}

/**
 * v1.6.1 -- "Artwork Generation Experience". The Target -> Resolved
 * Canon -> Provider -> Generate -> Preview -> Approve -> Publish flow
 * the release's own vision statement asks for: a producer picks a
 * Character (and, optionally, an Artwork Type and a Scene/ScenePlan),
 * sees exactly which of the five governed inputs (Style, Appearance,
 * Composition, Reference Set, Quality Profile) actually resolve for
 * that Character -- via `getCreativeBrief()`, the exact same
 * resolution `generate_take()` itself performs -- picks a Generation
 * Provider, and clicks one button. No prompt box anywhere in this
 * default view; the governed prompt `build_portrait_prompt()`
 * constructs is only ever visible behind the explicit "Advanced"
 * disclosure on a generated take, never something to author here.
 *
 * Every one of the five resolvers this panel calls into already
 * existed (v1.1.0 through v1.6.0) -- this is a new Studio surface
 * over already-built architecture, not new backend behavior; the one
 * genuinely new backend piece is `generate_for_target()`, which finds
 * or creates the right Artwork slot automatically so a producer never
 * needs to know or create one by hand first.
 */
export default function ArtworkGenerationPanel() {
  const [characters, setCharacters] = useState<CharacterOption[]>([]);
  const [scenePlans, setScenePlans] = useState<ScenePlanSummary[]>([]);
  const [loadError, setLoadError] = useState("");

  const [characterId, setCharacterId] = useState("");
  const [category, setCategory] = useState<string>(ARTWORK_CATEGORIES[0]);
  const [scenePlanId, setScenePlanId] = useState<string>("");
  const [providerId, setProviderId] = useState<string>("");

  const [brief, setBrief] = useState<CreativeBriefResponse | null>(null);
  const [briefLoading, setBriefLoading] = useState(false);
  const [briefError, setBriefError] = useState("");

  const [generating, setGenerating] = useState(false);
  const [generateError, setGenerateError] = useState("");

  const [artwork, setArtwork] = useState<ArtworkDetail | null>(null);
  const [lastTakeId, setLastTakeId] = useState<string | null>(null);

  const [takeBusyId, setTakeBusyId] = useState<string | null>(null);
  const [qualityBusyId, setQualityBusyId] = useState<string | null>(null);

  const [showAdvanced, setShowAdvanced] = useState(false);

  useEffect(() => {
    listCharacters()
      .then((options) => {
        setCharacters(options);
        setCharacterId((current) => current || options[0]?.id || "");
      })
      .catch((caught: unknown) => {
        setLoadError(
          caught instanceof Error ? caught.message : "Failed to load Characters.",
        );
      });

    listScenePlans()
      .then(setScenePlans)
      .catch(() => {
        // Scene Planning content is optional -- an empty picker is a
        // legitimate state (no ScenePlans authored yet), not an error
        // this panel should block on.
      });
  }, []);

  // Re-resolve the Creative Brief every time the Target changes, so
  // the checklist is always describing what "Generate" would
  // currently do -- never a stale resolution from a prior selection.
  useEffect(() => {
    if (!characterId) {
      setBrief(null);
      return;
    }

    let cancelled = false;
    setBriefLoading(true);
    setBriefError("");

    getCreativeBrief(characterId, category, scenePlanId || null)
      .then((loaded) => {
        if (cancelled) return;
        setBrief(loaded);
        setProviderId((current) => {
          if (current && loaded.providers.some((p) => p.provider_id === current)) {
            return current;
          }
          return loaded.providers.find((p) => p.is_default)?.provider_id
            ?? loaded.providers[0]?.provider_id
            ?? "";
        });
      })
      .catch((caught: unknown) => {
        if (!cancelled) {
          setBriefError(
            caught instanceof Error ? caught.message : "Failed to resolve Canon.",
          );
        }
      })
      .finally(() => {
        if (!cancelled) setBriefLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [characterId, category, scenePlanId]);

  const selectedCharacterName = useMemo(
    () => characters.find((c) => c.id === characterId)?.name ?? "",
    [characters, characterId],
  );

  async function refreshArtwork(artworkId: string) {
    const loaded = await getArtwork(artworkId);
    setArtwork(loaded);
  }

  async function handleGenerate() {
    if (!characterId) return;

    setGenerating(true);
    setGenerateError("");

    try {
      const result = await generateForTarget({
        character_id: characterId,
        category,
        scene_plan_id: scenePlanId || null,
        provider_id: providerId || null,
      });

      setBrief(result.brief);
      setLastTakeId(result.take_id);
      await refreshArtwork(result.artwork_id);
    } catch (caught) {
      setGenerateError(
        caught instanceof Error ? caught.message : "Failed to generate artwork.",
      );
    } finally {
      setGenerating(false);
    }
  }

  async function handleTakeAction(
    takeId: string,
    action: "approve" | "reject" | "publish",
  ) {
    if (!artwork) return;

    setTakeBusyId(takeId);

    try {
      if (action === "approve") await approveArtworkTake(takeId);
      else if (action === "reject") await rejectArtworkTake(takeId, "Rejected in Studio.");
      else await publishArtworkTake(takeId);

      await refreshArtwork(artwork.id);
    } catch (caught) {
      setGenerateError(
        caught instanceof Error ? caught.message : `Failed to ${action} take.`,
      );
    } finally {
      setTakeBusyId(null);
    }
  }

  async function handleEvaluateQuality(takeId: string) {
    if (!artwork) return;

    setQualityBusyId(takeId);

    try {
      await evaluateArtworkTakeQuality(takeId);
      await refreshArtwork(artwork.id);
    } catch (caught) {
      setGenerateError(
        caught instanceof Error ? caught.message : "Failed to evaluate quality.",
      );
    } finally {
      setQualityBusyId(null);
    }
  }

  const lastTake = artwork?.takes.find((take) => take.id === lastTakeId) ?? null;

  return (
    <div className="artwork-generation-panel">
      {/* ------------------------------------------------------ Target */}
      <Card title="Target" className="artwork-generation-target-card">
        <FormField label="Character" required>
          <select
            className="artwork-generation-select"
            value={characterId}
            onChange={(event) => setCharacterId(event.target.value)}
          >
            {characters.length === 0 && <option value="">No Characters found</option>}
            {characters.map((character) => (
              <option key={character.id} value={character.id}>
                {character.name}
              </option>
            ))}
          </select>
        </FormField>

        <FormField
          label="Scene"
          description="Optional -- ties this generation to a specific Scene Plan for production provenance."
        >
          <select
            className="artwork-generation-select"
            value={scenePlanId}
            onChange={(event) => setScenePlanId(event.target.value)}
          >
            <option value="">Optional</option>
            {scenePlans.map((plan) => (
              <option key={plan.id} value={plan.id}>
                {plan.book_title} -- {plan.name}
              </option>
            ))}
          </select>
        </FormField>

        <FormField label="Artwork Type">
          <select
            className="artwork-generation-select"
            value={category}
            onChange={(event) => setCategory(event.target.value)}
          >
            {ARTWORK_CATEGORIES.map((value) => (
              <option key={value} value={value}>
                {value.charAt(0).toUpperCase() + value.slice(1)}
              </option>
            ))}
          </select>
        </FormField>

        {loadError && <p className="artwork-generation-error">{loadError}</p>}
      </Card>

      {/* ---------------------------------------------- Resolved Canon */}
      <Card
        title="Resolved Canon"
        description={
          characterId
            ? `What Numeria will use to produce ${selectedCharacterName || "this Character"}.`
            : "Select a Character to resolve its governed Canon."
        }
        className="artwork-generation-canon-card"
      >
        {briefLoading && <p className="artwork-generation-note">Resolving...</p>}
        {briefError && <p className="artwork-generation-error">{briefError}</p>}

        {brief && !briefLoading && (
          <div className="artwork-generation-canon-list">
            <CanonRow label="Appearance" status={brief.appearance} />
            <CanonRow label="Style" status={brief.style} />
            <CanonRow label="Composition" status={brief.composition} />
            <CanonRow label="Reference Set" status={brief.reference_set} />
            <CanonRow label="Quality Profile" status={brief.quality_profile} />
            {scenePlanId && <CanonRow label="Scene Plan" status={brief.scene_plan} />}
          </div>
        )}
      </Card>

      {/* ------------------------------------------ Provider + Generate */}
      <Card title="Generation Provider" className="artwork-generation-provider-card">
        <FormField label="Provider">
          <select
            className="artwork-generation-select"
            value={providerId}
            onChange={(event) => setProviderId(event.target.value)}
            disabled={!brief || brief.providers.length === 0}
          >
            {(!brief || brief.providers.length === 0) && (
              <option value="">No providers registered</option>
            )}
            {brief?.providers.map((option) => (
              <option key={option.provider_id} value={option.provider_id}>
                {option.provider_id}
                {option.is_default ? " (default)" : ""}
              </option>
            ))}
          </select>
        </FormField>

        <Button
          onClick={handleGenerate}
          disabled={generating || !characterId || !brief || brief.providers.length === 0}
        >
          {generating ? "Generating..." : "Generate Artwork"}
        </Button>

        {generateError && <p className="artwork-generation-error">{generateError}</p>}
      </Card>

      {/* -------------------------------------------------------- Result */}
      {artwork && lastTake && (
        <Card
          title={`Artwork Take ${lastTake.id.split("-").pop()}`}
          className="artwork-generation-result-card"
        >
          <div className="artwork-generation-result-badges">
            <Badge tone={statusTone(lastTake.approval_status)}>
              {statusLabel(lastTake.approval_status)}
            </Badge>
            {lastTake.published && <Badge tone="success">★ LIVE</Badge>}
            {lastTake.quality?.status && (
              <Badge tone={qualityTone(lastTake.quality.status)}>
                Quality: {lastTake.quality.status}
              </Badge>
            )}
          </div>

          <img
            className="artwork-generation-result-image"
            src={mediaUrl("artwork-take", lastTake.id)}
            alt={lastTake.name}
          />

          <dl className="artwork-generation-result-meta">
            <div>
              <dt>Provider</dt>
              <dd>
                {String(lastTake.generation.provider_id ?? "–")}
                {lastTake.generation.provider_version
                  ? ` v${String(lastTake.generation.provider_version)}`
                  : ""}
              </dd>
            </div>
            <div>
              <dt>Generated</dt>
              <dd>{String(lastTake.generation.requested_at ?? "–")}</dd>
            </div>
            <div>
              <dt>Dimensions</dt>
              <dd>
                {lastTake.image.width ?? "?"}×{lastTake.image.height ?? "?"}px
              </dd>
            </div>
          </dl>

          <div className="artwork-generation-result-actions">
            <Button
              variant="secondary"
              disabled={takeBusyId === lastTake.id || lastTake.approval_status === "approved"}
              onClick={() => handleTakeAction(lastTake.id, "approve")}
            >
              Approve
            </Button>
            <Button
              variant="secondary"
              disabled={takeBusyId === lastTake.id}
              onClick={() => handleTakeAction(lastTake.id, "reject")}
            >
              Reject
            </Button>
            <Button variant="secondary" onClick={handleGenerate} disabled={generating}>
              Regenerate
            </Button>
            <Button
              disabled={
                takeBusyId === lastTake.id ||
                lastTake.approval_status !== "approved" ||
                lastTake.published
              }
              onClick={() => handleTakeAction(lastTake.id, "publish")}
            >
              Publish
            </Button>
            <Button
              variant="secondary"
              disabled={qualityBusyId === lastTake.id}
              onClick={() => handleEvaluateQuality(lastTake.id)}
            >
              {qualityBusyId === lastTake.id ? "Evaluating..." : "Re-evaluate Quality"}
            </Button>
          </div>

          <button
            type="button"
            className="artwork-generation-advanced-toggle"
            onClick={() => setShowAdvanced((value) => !value)}
          >
            {showAdvanced ? "Hide Advanced" : "Advanced"}
          </button>

          {showAdvanced && (
            <div className="artwork-generation-advanced">
              <h4>Generated Prompt</h4>
              <p className="artwork-generation-advanced-prompt">
                {String(lastTake.generation.prompt ?? "No prompt recorded.")}
              </p>
              <h4>Raw Generation Metadata</h4>
              <pre className="artwork-generation-advanced-json">
                {JSON.stringify(lastTake.generation, null, 2)}
              </pre>
            </div>
          )}
        </Card>
      )}

      {/* ------------------------------------------------------- History */}
      {artwork && artwork.takes.length > 0 && (
        <Card title="History" className="artwork-generation-history-card">
          <ol className="artwork-generation-history-list">
            {artwork.takes.map((take, index) => (
              <li
                key={take.id}
                className={
                  take.id === lastTake?.id
                    ? "artwork-generation-history-item active"
                    : "artwork-generation-history-item"
                }
              >
                <span className="artwork-generation-history-version">
                  Attempt {index + 1}
                </span>
                <Badge tone={statusTone(take.approval_status)}>
                  {statusLabel(take.approval_status)}
                </Badge>
                {take.published && <Badge tone="success">Published</Badge>}
                {take.id !== lastTake?.id && (
                  <button
                    type="button"
                    className="artwork-generation-history-view"
                    onClick={() => setLastTakeId(take.id)}
                  >
                    View
                  </button>
                )}
              </li>
            ))}
          </ol>
        </Card>
      )}
    </div>
  );
}
