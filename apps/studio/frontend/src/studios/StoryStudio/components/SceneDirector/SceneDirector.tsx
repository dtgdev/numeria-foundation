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

import { useEffect, useState } from "react";

import type { CanonEntity } from "../../../../api";
import {
  applySceneContext,
  assistSceneField,
  type SceneAssistResponse,
  type SceneAtmosphereValue,
  type SceneContextField,
} from "../../../../api/sceneContext";

import { Badge, Button, Card } from "../../../../components/ui";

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
    let value: unknown;
    if (finding.field === "atmosphere") {
      value = {
        time_of_day: proposal.timeOfDay,
        weather: proposal.weather,
        mood: proposal.moods
          .split(",")
          .map((mood) => mood.trim())
          .filter(Boolean),
      };
    } else if (finding.field === "location") {
      value = { id: proposal.locationId };
    } else {
      value = proposal.text;
    }
    setApplying(true);
    setApplyDiagnostics([]);
    setError("");
    try {
      const result = await applySceneContext(
        scene.id,
        finding.field,
        value,
      );
      if (!result.applied) {
        setApplyDiagnostics(result.diagnostics);
        return;
      }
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
      setError(
        exc instanceof Error ? exc.message : "Canon write failed.",
      );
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
                  <Button
                    onClick={() => void accept()}
                    disabled={applying}
                  >
                    {applying
                      ? "Validating..."
                      : "Accept Suggestion"}
                  </Button>
                  <Button
                    onClick={() => {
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
