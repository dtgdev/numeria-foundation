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

/** Row of the "Resolved Creative Brief" -- a checkmark (or dash), the
 * governed input's own label, and (stacked underneath, not crammed
 * onto one line) the resolved record's own name -- never a prompt
 * fragment. Reads like a brief being assembled, not a form being
 * filled in. */
function CanonRow({
  label,
  status,
}: {
  label: string;
  status: ResolvedBibleStatus;
}) {
  return (
    <div
      className={
        status.resolved
          ? "artwork-generation-canon-row"
          : "artwork-generation-canon-row is-unresolved"
      }
    >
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
      <div className="artwork-generation-canon-text">
        <span className="artwork-generation-canon-label">{label}</span>
        <span className="artwork-generation-canon-value">
          {status.resolved ? status.name : "Not authored yet"}
        </span>
      </div>
    </div>
  );
}

type ReadinessTone = "ok" | "warn" | "block";

interface ReadinessRow {
  label: string;
  tone: ReadinessTone;
}

function readinessIcon(tone: ReadinessTone): string {
  if (tone === "ok") return "✓";
  if (tone === "warn") return "⚠";
  return "✕";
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
 *
 * v1.6.2 -- "Artwork Generation Experience Polish". A round of pure
 * UX feedback on the above, none of it a backend change: the
 * Generation Provider select now shows a producer-facing name and a
 * "Ready" badge instead of a raw `provider_id`; the Resolved Canon
 * checklist is now titled "Resolved Creative Brief" and reads as a
 * brief (label, then its resolved value on its own line) rather than
 * a flat table; a new Generation Readiness card sits directly above
 * the (now visually heavier) Generate button, gating it red only when
 * there's truly nothing to generate with (no Character, no ready
 * Provider) and warning-but-allowing when some optional governed
 * input hasn't been authored yet; the Target card shows a small
 * thumbnail of whatever Artwork already exists for this exact Target,
 * if any; and a fresh, successful generation gets a celebratory
 * result header that a merely-viewed prior Attempt does not.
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
  // v1.6.2 -- true only immediately after a Generate click resolves;
  // cleared as soon as the Target changes or a producer browses to an
  // older Attempt via History's "View" -- the celebration belongs to
  // the click that produced it, not to every later look at the take.
  const [justGenerated, setJustGenerated] = useState(false);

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
    setJustGenerated(false);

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

  const selectedProvider = useMemo(
    () => brief?.providers.find((p) => p.provider_id === providerId) ?? null,
    [brief, providerId],
  );

  // v1.6.2 -- "Generation Readiness". Nothing among the five governed
  // Bibles ever blocks Generate -- every one of them already resolves
  // "quiet if absent" (see `numeria_forge.artwork.pipeline`'s own
  // resolver contract), so a missing one is a warning, never a wall.
  // The only two things that truly block are having no Character and
  // having no ready Provider at all -- both mean there is nothing to
  // generate *with*, not just something ungoverned.
  // v1.6.3 -- "Real Provider Readiness" extends this card with real
  // provider-diagnostic rows. Blocking conditions (spec's own list,
  // verbatim): no Character; no selected provider; provider not
  // registered; provider disabled; credentials missing; invalid
  // provider configuration. Nonblocking warnings: Appearance missing;
  // Reference Set missing; selected provider doesn't support
  // reference images; optional Scene Plan absent. Every governed
  // Bible still resolves "quiet if absent" server-side (see
  // `numeria_forge.artwork.pipeline`'s own resolver contract) -- a
  // missing one is always a warning here, never a wall; only "there
  // is nothing to generate with at all" (no Character, no ready
  // Provider) truly blocks.
  const providerDiagnosticLabels: Record<string, string> = {
    "generation.provider-not-registered": "Provider Not Registered",
    "generation.provider-disabled": "Provider Disabled",
    "generation.credentials-missing": "Provider Credentials Missing",
    "generation.configuration-invalid": "Provider Configuration Invalid",
    "generation.model-missing": "Provider Configuration Invalid",
    "generation.output-format-unsupported": "Provider Configuration Invalid",
    "generation.output-size-invalid": "Provider Configuration Invalid",
    "generation.provider-not-ready": "Provider Not Ready",
  };

  const readiness = useMemo(() => {
    const rows: ReadinessRow[] = [];

    const hasCharacter = Boolean(characterId);
    rows.push({
      label: hasCharacter ? "Character Selected" : "No Character Selected",
      tone: hasCharacter ? "ok" : "block",
    });

    if (!providerId) {
      rows.push({ label: "No Provider Selected", tone: "block" });
    } else if (!selectedProvider?.ready) {
      const diagnosticLabels = (selectedProvider?.diagnostics ?? [])
        .map((d) => providerDiagnosticLabels[d.code])
        .filter((label, index, all): label is string => Boolean(label) && all.indexOf(label) === index);

      if (diagnosticLabels.length > 0) {
        for (const label of diagnosticLabels) {
          rows.push({ label, tone: "block" });
        }
      } else {
        rows.push({ label: "Provider Not Ready", tone: "block" });
      }
    } else {
      rows.push({ label: "Provider Ready", tone: "ok" });
    }

    const bibleFields: Array<[string, ResolvedBibleStatus | undefined]> = brief
      ? [
          ["Style", brief.style],
          ["Appearance", brief.appearance],
          ["Composition", brief.composition],
          ["Reference Set", brief.reference_set],
          ["Quality Profile", brief.quality_profile],
        ]
      : [];

    const resolvedCount = bibleFields.filter(([, status]) => status?.resolved).length;
    const foundationCore = brief
      ? brief.style.resolved && brief.composition.resolved && brief.quality_profile.resolved
      : false;

    if (brief) {
      rows.push({
        label: foundationCore ? "Canon Complete" : "Canon Incomplete",
        tone: foundationCore ? "ok" : "warn",
      });

      for (const [label, status] of bibleFields) {
        if (!status?.resolved) {
          rows.push({ label: `${label} Missing`, tone: "warn" });
        }
      }
    }

    // Only a meaningful warning once a Reference Set actually resolved
    // for this Character -- otherwise "doesn't support reference
    // images" is a moot fact about a capability nothing would use
    // anyway, and once the provider itself isn't even registered
    // (`provider_kind === "unknown"`) it has no real capability to
    // report at all.
    if (
      selectedProvider &&
      brief?.reference_set.resolved &&
      selectedProvider.provider_kind !== "unknown" &&
      !selectedProvider.supports_reference_images
    ) {
      rows.push({
        label: `${selectedProvider.display_name} Doesn't Support Reference Images`,
        tone: "warn",
      });
    }

    if (scenePlanId) {
      rows.push({ label: "Scene Linked", tone: "ok" });
    } else if (brief) {
      rows.push({ label: "Scene Plan Not Linked", tone: "warn" });
    }

    const blocked = rows.some((row) => row.tone === "block");
    const warned = rows.some((row) => row.tone === "warn");
    const overall: ReadinessTone = blocked ? "block" : warned ? "warn" : "ok";

    return {
      rows,
      overall,
      resolvedCount,
      resolvedTotal: bibleFields.length,
    };
  }, [characterId, providerId, selectedProvider, brief, scenePlanId]);

  async function refreshArtwork(artworkId: string) {
    const loaded = await getArtwork(artworkId);
    setArtwork(loaded);
  }

  async function handleGenerate() {
    if (!characterId || readiness.overall === "block") return;

    setGenerating(true);
    setGenerateError("");
    setJustGenerated(false);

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
      setJustGenerated(true);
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
        <div className="artwork-generation-target-layout">
          <div className="artwork-generation-target-thumb">
            {brief?.current_artwork ? (
              <>
                <img
                  src={mediaUrl("artwork-take", brief.current_artwork.take_id)}
                  alt={`Current artwork for ${selectedCharacterName || "this Target"}`}
                />
                <Badge tone={statusTone(brief.current_artwork.approval_status)}>
                  {brief.current_artwork.published
                    ? "★ Published"
                    : statusLabel(brief.current_artwork.approval_status)}
                </Badge>
              </>
            ) : (
              <div className="artwork-generation-target-thumb-empty">
                <span>No artwork yet</span>
              </div>
            )}
          </div>

          <div className="artwork-generation-target-fields">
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
          </div>
        </div>

        {loadError && <p className="artwork-generation-error">{loadError}</p>}
      </Card>

      {/* -------------------------------------- Resolved Creative Brief */}
      <Card
        title="Resolved Creative Brief"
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
            {scenePlanId && <CanonRow label="Scene" status={brief.scene_plan} />}
          </div>
        )}
      </Card>

      {/* ------------------------------------------------- Provider */}
      <Card title="Generation Provider" className="artwork-generation-provider-card">
        <FormField
          label="Provider"
          description={
            selectedProvider && !selectedProvider.ready
              ? "This provider is registered but not ready -- see the diagnostics below. It can't be used to generate until it's ready."
              : undefined
          }
        >
          <div className="artwork-generation-provider-row">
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
                <option
                  key={option.provider_id}
                  value={option.provider_id}
                  // v1.6.3 -- "Real Provider Readiness". A non-ready
                  // provider stays visible in this list (so a producer
                  // can see it exists and read its diagnostics) but is
                  // never selectable for generation -- the spec's own
                  // "Provider Selector Behavior" requirement. The
                  // currently-selected option is never disabled even if
                  // it's unready, so its own diagnostics remain visible
                  // rather than the select silently jumping away from it.
                  disabled={!option.ready && option.provider_id !== providerId}
                >
                  {option.display_name}
                  {option.is_default ? " (default)" : ""}
                  {!option.ready ? " -- Not Ready" : ""}
                </option>
              ))}
            </select>
            {selectedProvider && (
              <Badge tone={selectedProvider.ready ? "success" : "neutral"}>
                {selectedProvider.ready ? "✓ Ready" : "Not Ready"}
              </Badge>
            )}
          </div>
        </FormField>

        {selectedProvider && selectedProvider.diagnostics.length > 0 && (
          <ul className="artwork-generation-provider-diagnostics">
            {selectedProvider.diagnostics.map((diagnostic) => (
              <li key={diagnostic.code}>{diagnostic.message}</li>
            ))}
          </ul>
        )}
      </Card>

      {/* ------------------------------------------ Generation Readiness */}
      <Card
        title="Generation Readiness"
        className={`artwork-generation-readiness-card artwork-generation-readiness-${readiness.overall}`}
      >
        <ul className="artwork-generation-readiness-list">
          {readiness.rows.map((row) => (
            <li
              key={row.label}
              className={`artwork-generation-readiness-row artwork-generation-readiness-row-${row.tone}`}
            >
              <span aria-hidden="true">{readinessIcon(row.tone)}</span>
              {row.label}
            </li>
          ))}
        </ul>

        {readiness.resolvedTotal > 0 && (
          <p className="artwork-generation-readiness-summary">
            Ready: {readiness.resolvedCount} / {readiness.resolvedTotal}
          </p>
        )}

        <Button
          className="artwork-generation-cta"
          fullWidth
          onClick={handleGenerate}
          disabled={generating || readiness.overall === "block"}
        >
          {generating ? "Generating..." : "Generate Artwork"}
        </Button>

        {readiness.overall === "warn" && !generating && (
          <p className="artwork-generation-note">
            Some governed inputs aren't authored yet -- Numeria will still
            generate, using its own structural defaults for whatever's
            missing.
          </p>
        )}

        {generateError && <p className="artwork-generation-error">{generateError}</p>}
      </Card>

      {/* -------------------------------------------------------- Result */}
      {artwork && lastTake && (
        <Card
          title={
            justGenerated
              ? "🎉 Artwork Generated"
              : `Artwork Take ${lastTake.id.split("-").pop()}`
          }
          className={
            justGenerated
              ? "artwork-generation-result-card artwork-generation-result-celebrate"
              : "artwork-generation-result-card"
          }
        >
          {/* v1.6.5 -- "Image-First Result Card". The generated image
              is the emotional payoff of this whole page -- it now
              renders immediately under the title, before any text,
              per this release's own design note: "people remember
              what they see, not what they read." Fields that used to
              compete with it for top-of-card attention (checksums,
              the raw timestamp, pixel dimensions) moved into the
              Advanced panel below -- still one click away, never
              deleted, just no longer fighting the image for the
              producer's first glance. */}
          <img
            className="artwork-generation-result-image"
            src={mediaUrl("artwork-take", lastTake.id)}
            alt={lastTake.name}
          />

          <div className="artwork-generation-result-summary">
            <p className="artwork-generation-result-take-id">
              Take {lastTake.id.split("-").pop()}
            </p>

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
              {/* v1.6.4 -- "First Real Image". `model` only ever appears
                  for a provider that records provenance beyond id/version
                  (the placeholder never sets `provider_metadata` at all --
                  see `pipeline.py`'s own "quiet if absent" convention). */}
              {typeof lastTake.generation.provider_metadata === "object" &&
                lastTake.generation.provider_metadata !== null &&
                "model" in (lastTake.generation.provider_metadata as Record<string, unknown>) && (
                  <div>
                    <dt>Model</dt>
                    <dd>
                      {String(
                        (lastTake.generation.provider_metadata as Record<string, unknown>)
                          .model ?? "–"
                      )}
                    </dd>
                  </div>
                )}
            </dl>
          </div>

          {/* v1.6.4 -- "First Real Image". Non-fatal `generation.*`
              diagnostics -- still surfaced prominently (safety-
              relevant), just below the compact summary now instead of
              inside a six-field grid. */}
          {Array.isArray(lastTake.generation.diagnostics) &&
            (lastTake.generation.diagnostics as unknown[]).length > 0 && (
              <ul className="artwork-generation-result-diagnostics">
                {(lastTake.generation.diagnostics as string[]).map((diagnostic) => (
                  <li key={diagnostic}>{diagnostic}</li>
                ))}
              </ul>
            )}

          {/* v1.6.4 -- "First Real Image". Failed/warned quality
              checks, when this take has been evaluated -- mirrors
              AssetDetailPanel.tsx's own "only show what needs
              attention" convention rather than repeating every
              passing check. */}
          {Array.isArray(lastTake.quality?.checks) &&
            (lastTake.quality!.checks ?? []).some((check) => !check.passed) && (
              <ul className="artwork-generation-result-quality-checks">
                {(lastTake.quality!.checks ?? [])
                  .filter((check) => !check.passed)
                  .map((check) => (
                    <li key={check.code}>
                      {check.label}: {check.message}
                    </li>
                  ))}
              </ul>
            )}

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
              {/* v1.6.5 -- "Image-First Result Card". Dimensions and
                  both checksums moved here from the primary summary --
                  audit-trail detail a producer can still reach in one
                  click, no longer competing with the image and the
                  Take/Quality/Provider/Model summary for top-of-card
                  attention. */}
              <dl className="artwork-generation-result-meta">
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
                {typeof lastTake.generation.prompt_checksum === "string" && (
                  <div>
                    <dt>Prompt Checksum</dt>
                    <dd className="artwork-generation-result-checksum">
                      {String(lastTake.generation.prompt_checksum).slice(0, 16)}…
                    </dd>
                  </div>
                )}
                {typeof lastTake.image.checksum === "string" && (
                  <div>
                    <dt>Output Checksum</dt>
                    <dd className="artwork-generation-result-checksum">
                      {String(lastTake.image.checksum).slice(0, 16)}…
                    </dd>
                  </div>
                )}
              </dl>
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
          {/* v1.6.5 -- "Image-First Result Card". Each attempt now
              carries its own thumbnail -- a git-commit-with-a-preview
              feel: scan the images to find the take you remember,
              read the badge only to confirm its status, rather than
              reading "Attempt 3" text and having to click through to
              see what it actually looked like. */}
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
                <img
                  className="artwork-generation-history-thumb"
                  src={mediaUrl("artwork-take", take.id)}
                  alt={take.name}
                  loading="lazy"
                />
                <div className="artwork-generation-history-info">
                  <span className="artwork-generation-history-version">
                    Attempt {index + 1}
                  </span>
                  <div className="artwork-generation-history-badges">
                    <Badge tone={statusTone(take.approval_status)}>
                      {statusLabel(take.approval_status)}
                    </Badge>
                    {take.published && <Badge tone="success">Published</Badge>}
                  </div>
                </div>
                {take.id !== lastTake?.id && (
                  <button
                    type="button"
                    className="artwork-generation-history-view"
                    onClick={() => {
                      setLastTakeId(take.id);
                      setJustGenerated(false);
                    }}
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
