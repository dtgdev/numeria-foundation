/** v4.35.0 -- "Scene Context & Assisted Story Direction".
 *
 * The Story Director for a selected Scene: deterministic findings
 * (each naming exactly one authorable Canon field) with a Help Me
 * flow -- Finding -> Help Me -> Draft Suggestion -> Review/Edit ->
 * Accept -> Validate -> Write to Canon. The UI keeps the trust
 * boundary visible: findings are deterministic Canon facts; a
 * proposal is explicitly labeled "AI suggestion" (or "Derived from
 * Canon" for reference fields) and is never Canon until accepted;
 * an accepted value only persists after the backend's deterministic
 * validation passes. No health percentage -- the findings are the
 * signal.
 */

import { useEffect, useMemo, useState } from "react";

import type { CanonEntity } from "../../../../api";
import { DraftApiError } from "../../../../api/drafts";
import {
  assistSceneField,
  type SceneAssistResponse,
  type SceneAtmosphereValue,
  type SceneContextField,
} from "../../../../api/sceneContext";

import { Badge, Button, Card } from "../../../../components/ui";
import DraftStatus from "../../../../drafts/DraftStatus";
import { SIGNED_OUT } from "../../../../drafts/deviceStore";
import type { DeviceDraft } from "../../../../drafts/deviceStore";
import { draftLane } from "../../../../drafts/draftLane";
import { takeResume } from "../../../../drafts/resume";
import { useDraftLane } from "../../../../drafts/useDraftLane";
import { useAuth, useStudio } from "../../../../hooks";

import {
  resolveSceneFindings,
  type SceneFinding,
} from "../../sceneContext";

import "./SceneDirector.css";

interface ProposalState {
  finding: SceneFinding;
  response: SceneAssistResponse;
  /** Editable draft for text fields. */
  text: string;
  /** Editable draft for atmosphere. */
  timeOfDay: string;
  weather: string;
  moods: string;
  /** Proposed location id (not editable -- accept or discard). */
  locationId: string;
}

/** Studio Draft Lane: a proposal being reviewed is an edit draft of one
 * scene field. `field`/`value` are what promotion writes; `_ui` keeps the
 * proposal as shown, so it can be resumed exactly. */
interface DirectorDraft {
  field: SceneContextField;
  value: unknown;
  _ui: ProposalState;
}

function proposalValue(proposal: ProposalState): unknown {
  const { finding } = proposal;
  if (finding.field === "atmosphere") {
    return {
      time_of_day: proposal.timeOfDay,
      weather: proposal.weather,
      mood: proposal.moods
        .split(",")
        .map((mood) => mood.trim())
        .filter(Boolean),
    };
  }
  if (finding.field === "location") return { id: proposal.locationId };
  return proposal.text;
}

function isAtmosphere(
  value: SceneAssistResponse["suggestion"],
): value is SceneAtmosphereValue {
  return (
    typeof value === "object" &&
    value !== null &&
    "mood" in value
  );
}

export default function SceneDirector({
  scene,
  entities,
  onApplied,
}: {
  scene: CanonEntity;
  entities: CanonEntity[];
  onApplied: () => void;
}) {
  const [findings, setFindings] = useState<SceneFinding[]>(() =>
    resolveSceneFindings(scene),
  );
  const [loadingField, setLoadingField] =
    useState<SceneContextField | null>(null);
  const [proposal, setProposal] = useState<ProposalState | null>(null);
  const [error, setError] = useState("");
  const [applying, setApplying] = useState(false);
  const [applyDiagnostics, setApplyDiagnostics] = useState<string[]>(
    [],
  );
  const [savedField, setSavedField] = useState<string | null>(null);
  const [savedPreview, setSavedPreview] = useState("");

  // Studio Draft Lane (Release 1).
  const proposalField = proposal?.finding.field ?? null;
  const lane = useDraftLane<DirectorDraft>({
    kind: "scene-context",
    scope: `scene-director:${scene.id}:${proposalField ?? "none"}`,
    targetId: scene.id,
    enabled: proposal !== null,
    title: (content) => `${scene.name} · ${content.field}`,
  });
  const { update: updateLaneDraft, restored, ackRestored } = lane;
  const draftContent = useMemo<DirectorDraft | null>(
    () => (proposal ? { field: proposal.finding.field, value: proposalValue(proposal), _ui: proposal } : null),
    [proposal],
  );

  useEffect(() => {
    if (draftContent) updateLaneDraft(draftContent);
  }, [draftContent, updateLaneDraft]);

  useEffect(() => {
    if (!restored) return;
    setProposal(restored._ui);
    ackRestored();
  }, [restored, ackRestored]);

  // Saved proposals for this scene, to resume (also the target of Home's "Resume").
  const { user } = useAuth();
  const { activeWorkspaceId } = useStudio();
  const [savedDrafts, setSavedDrafts] = useState<DeviceDraft[]>([]);
  useEffect(() => {
    let cancelled = false;
    const account = user?.id ?? SIGNED_OUT;
    const load = () =>
      void draftLane()
        .list(account, user ? activeWorkspaceId : null)
        .then((drafts) => {
          if (cancelled) return;
          const mine = drafts.filter((d) => d.scope.startsWith(`scene-director:${scene.id}:`));
          setSavedDrafts(mine);
          const resume = mine.find((d) => takeResume(d.scope));
          if (resume) setProposal((resume.content as DirectorDraft)._ui);
        })
        .catch(() => undefined);
    load();
    const unsubscribe = draftLane().subscribe(load);
    return () => {
      cancelled = true;
      unsubscribe();
    };
  }, [scene.id, user, activeWorkspaceId]);

  /* Findings re-derive whenever the scene data refreshes (v4.39.1:
     the backend now invalidates its Canon cache after a write, so a
     refresh genuinely resolves the finding). */
  useEffect(() => {
    setFindings(resolveSceneFindings(scene));
  }, [scene]);

  /* Transient UI state resets only when the user moves to a
     different scene -- not on every refetch of the same scene,
     which would wipe the "Saved to Canon" confirmation right after
     an accepted suggestion (v4.39.1). */
  useEffect(() => {
    setProposal(null);
    setError("");
    setApplyDiagnostics([]);
    setSavedField(null);
    setSavedPreview("");
  }, [scene.id]);

  async function helpMe(finding: SceneFinding) {
    setError("");
    setApplyDiagnostics([]);
    setSavedField(null);
    setLoadingField(finding.field);
    try {
      const response = await assistSceneField(
        scene.id,
        finding.field,
      );
      const suggestion = response.suggestion;
      setProposal({
        finding,
        response,
        text: typeof suggestion === "string" ? suggestion : "",
        timeOfDay: isAtmosphere(suggestion)
          ? suggestion.time_of_day
          : "",
        weather: isAtmosphere(suggestion) ? suggestion.weather : "",
        moods: isAtmosphere(suggestion)
          ? suggestion.mood.join(", ")
          : "",
        locationId:
          typeof suggestion === "object" &&
          suggestion !== null &&
          "id" in suggestion
            ? (suggestion as { id: string }).id
            : "",
      });
    } catch (exc) {
      setError(
        exc instanceof Error ? exc.message : "Assistance failed.",
      );
    } finally {
      setLoadingField(null);
    }
  }

  async function accept() {
    if (!proposal) return;
    const { finding } = proposal;
    const value = proposalValue(proposal);
    setApplying(true);
    setApplyDiagnostics([]);
    setError("");
    try {
      await lane.promote({ field: finding.field, value, _ui: proposal });
      lane.finish();
      setSavedField(finding.field);
      setSavedPreview(
        typeof value === "string"
          ? value.length > 120
            ? `${value.slice(0, 120)}...`
            : value
          : "",
      );
      setProposal(null);
      setFindings((current) =>
        current.filter((item) => item.id !== finding.id),
      );
      onApplied();
    } catch (exc) {
      const diagnostics =
        exc instanceof DraftApiError && Array.isArray(exc.detail?.diagnostics)
          ? (exc.detail?.diagnostics as string[])
          : [];
      if (diagnostics.length > 0) {
        setApplyDiagnostics(diagnostics);
      } else {
        setError(
          exc instanceof Error ? exc.message : "Canon write failed.",
        );
      }
    } finally {
      setApplying(false);
    }
  }

  const locationName = proposal?.locationId
    ? entities.find((entity) => entity.id === proposal.locationId)
        ?.name ?? proposal.locationId
    : "";

  return (
    <Card
      title="Story Director"
      description="Deterministic findings computed from this scene's real Canon -- never AI. Numeria can help you author what's missing; you review, edit, and accept before anything becomes Canon."
    >
      <div className="scene-director">
        <div className="scene-director-state">
          {findings.length === 0 ? (
            <>
              <Badge tone="success">All clear</Badge>
              <span>No structural findings for this scene.</span>
            </>
          ) : (
            <>
              <Badge tone="warning">Review needed</Badge>
              <span>
                {findings.length}{" "}
                {findings.length === 1 ? "finding" : "findings"}
              </span>
            </>
          )}
        </div>

        {savedField && (
          <div className="scene-director-saved">
            <p>
              ✓ Saved to Canon -- written to this scene's{" "}
              <code>{savedField}</code> field (validated before the
              write). The matching finding above is resolved.
            </p>
            {savedPreview && (
              <p className="scene-director-saved-value">
                &ldquo;{savedPreview}&rdquo;
              </p>
            )}
          </div>
        )}

        {error && <p className="scene-director-error">{error}</p>}

        {!proposal && savedDrafts.length > 0 && (
          <div className="scene-director-saved-drafts">
            {savedDrafts.map((d) => (
              <Button
                key={d.id}
                variant="secondary"
                onClick={() => setProposal((d.content as DirectorDraft)._ui)}
              >
                Resume your {(d.content as DirectorDraft).field} draft
              </Button>
            ))}
          </div>
        )}

        {findings.map((finding) => (
          <article
            key={finding.id}
            className={`scene-director-finding ${finding.severity}`}
          >
            <div className="scene-director-finding-head">
              <Badge
                tone={
                  finding.severity === "warning"
                    ? "warning"
                    : "neutral"
                }
              >
                {finding.severity}
              </Badge>
              <strong>{finding.title}</strong>
            </div>
            <p>{finding.message}</p>
            <p className="scene-director-target">
              Canon target: <code>{finding.field}</code>
            </p>
            {finding.authorable &&
              proposal?.finding.id !== finding.id && (
                <Button
                  onClick={() => void helpMe(finding)}
                  disabled={loadingField !== null}
                >
                  {loadingField === finding.field
                    ? "Drafting..."
                    : "Help Me Author It"}
                </Button>
              )}

            {proposal?.finding.id === finding.id && (
              <div className="scene-director-proposal">
                <div className="scene-director-proposal-head">
                  <span className="scene-director-proposal-kicker">
                    {proposal.response.source === "ai"
                      ? "AI suggestion -- not Canon until you accept"
                      : "Derived from Canon -- not Canon until you accept"}
                  </span>
                  {proposal.response.model && (
                    <small>{proposal.response.model}</small>
                  )}
                </div>

                {finding.field === "atmosphere" ? (
                  <div className="scene-director-atmosphere-edit">
                    <label>
                      Time of day
                      <input
                        value={proposal.timeOfDay}
                        onChange={(event) =>
                          setProposal({
                            ...proposal,
                            timeOfDay: event.target.value,
                          })
                        }
                      />
                    </label>
                    <label>
                      Weather
                      <input
                        value={proposal.weather}
                        onChange={(event) =>
                          setProposal({
                            ...proposal,
                            weather: event.target.value,
                          })
                        }
                      />
                    </label>
                    <label>
                      Mood (comma-separated, governed vocabulary)
                      <input
                        value={proposal.moods}
                        onChange={(event) =>
                          setProposal({
                            ...proposal,
                            moods: event.target.value,
                          })
                        }
                      />
                    </label>
                  </div>
                ) : finding.field === "location" ? (
                  <p className="scene-director-location-proposal">
                    Set this scene's location to{" "}
                    <strong>{locationName}</strong>
                  </p>
                ) : (
                  <textarea
                    className="scene-director-proposal-text"
                    value={proposal.text}
                    rows={4}
                    onChange={(event) =>
                      setProposal({
                        ...proposal,
                        text: event.target.value,
                      })
                    }
                  />
                )}

                {proposal.response.based_on.length > 0 && (
                  <div className="scene-director-based-on">
                    <strong>Based on:</strong>
                    <ul>
                      {proposal.response.based_on.map((item) => (
                        <li key={item}>{item}</li>
                      ))}
                    </ul>
                  </div>
                )}

                <DraftStatus lane={lane} />

                {applyDiagnostics.length > 0 && (
                  <div className="scene-director-diagnostics">
                    <strong>Validation blocked the write:</strong>
                    <ul>
                      {applyDiagnostics.map((diagnostic) => (
                        <li key={diagnostic}>{diagnostic}</li>
                      ))}
                    </ul>
                  </div>
                )}

                <div className="scene-director-proposal-actions">
                  <Button requires="canon.write"
                    onClick={() => void accept()}
                    disabled={applying}
                  >
                    {applying
                      ? "Validating..."
                      : "Accept Suggestion"}
                  </Button>
                  <Button
                    onClick={() => {
                      void lane.discard();
                      setProposal(null);
                      setApplyDiagnostics([]);
                    }}
                    disabled={applying}
                  >
                    Discard
                  </Button>
                </div>
              </div>
            )}
          </article>
        ))}
      </div>
    </Card>
  );
}
