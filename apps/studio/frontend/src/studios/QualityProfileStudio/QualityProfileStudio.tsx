import { useEffect, useState } from "react";

import "./QualityProfileStudio.css";

import {
  createQualityProfile,
  getQualityFormats,
  getQualityProfile,
  listQualityProfiles,
  publishQualityProfile,
  updateQualityProfile,
  type QualityProfileDetail,
  type QualityProfileGovernedFields,
  type QualityProfileSummary,
  type ResolvedArtworkQualityProfile,
} from "../../api/qualityProfile";
import { Button, FormField, StatusMessage, TextInput } from "../../components/ui";
import type { BadgeTone } from "../../components/ui";
import {
  BibleDiagnosticsPanel,
  BibleMetadataPanel,
  BibleRail,
  BibleResolvedSpecificationPanel,
  BibleUsagePanel,
  type BibleListItem,
  type BibleResolvedField,
  type BibleUsageItem,
} from "../../components/bible";

//  Every `require_*` governed flag, in display order -- labels are
//  derived, never a second hand-typed vocabulary of field names.
const REQUIRE_FLAG_FIELDS: Array<{
  key: keyof QualityProfileGovernedFields;
  label: string;
  description: string;
}> = [
  {
    key: "require_style_bible",
    label: "Require Style Bible",
    description: "The take's generation must record a resolved Style Bible id.",
  },
  {
    key: "require_appearance_bible",
    label: "Require Appearance Bible",
    description: "Portrait takes must record a resolved Character Appearance Bible id.",
  },
  {
    key: "require_composition_bible",
    label: "Require Composition Bible",
    description: "The take's generation must record a resolved Composition Bible id.",
  },
  {
    key: "require_prompt_checksum",
    label: "Require Prompt Checksum",
    description: "The take must record a SHA-256 checksum of the exact prompt sent to the provider.",
  },
  {
    key: "require_output_checksum",
    label: "Require Output Checksum",
    description: "The take must record a SHA-256 checksum of the generated image bytes.",
  },
];

function emptyFields(): QualityProfileGovernedFields {
  return {
    name: "",
    is_default: false,
    minimum_width: 1024,
    minimum_height: 1024,
    allowed_formats: [],
    require_style_bible: true,
    require_appearance_bible: true,
    require_composition_bible: true,
    require_prompt_checksum: true,
    require_output_checksum: true,
  };
}

function fieldsFromDetail(detail: QualityProfileDetail): QualityProfileGovernedFields {
  return {
    ...detail.fields,
    allowed_formats: [...detail.fields.allowed_formats],
  };
}

function usageStatusTone(status: string): BadgeTone {
  if (status === "PASS") return "success";
  if (status === "WARNING") return "warning";
  if (status === "FAIL") return "danger";
  return "neutral";
}

function toggleListValue(list: string[], value: string): string[] {
  return list.includes(value) ? list.filter((entry) => entry !== value) : [...list, value];
}

// v1.14.3 -- "Artwork Quality Evaluation Transparency". The real,
// fixed set of checks `numeria_forge.quality.evaluator.evaluate()`
// runs against every take -- distinct from `REQUIRE_FLAG_FIELDS`
// above, which only toggles whether the *_PROVENANCE checks run at
// all. This is deliberately NOT a speculative aesthetic/AI-vision
// checklist (character-consistency %, composition-compliance %, ...)
// -- the evaluator only performs deterministic format/dimension/
// provenance checks, and this panel says so honestly rather than
// promising capability that doesn't exist yet.
const EVALUATED_CHECKS: Array<{
  code: string;
  label: string;
  severity: "Blocking" | "Advisory";
  description: string;
  requireFlag?: keyof QualityProfileGovernedFields;
}> = [
  {
    code: "quality.format-not-allowed",
    label: "Output Format",
    severity: "Blocking",
    description: "The generated image's format must be one of this profile's Allowed Formats.",
  },
  {
    code: "quality.width-below-minimum",
    label: "Minimum Width",
    severity: "Blocking",
    description: "The generated image's width must meet this profile's Minimum Width.",
  },
  {
    code: "quality.height-below-minimum",
    label: "Minimum Height",
    severity: "Blocking",
    description: "The generated image's height must meet this profile's Minimum Height.",
  },
  {
    code: "quality.generation-validation-failed",
    label: "Generation-Time Validation",
    severity: "Blocking",
    description: "The take's own generation-time validation (schema/provenance shape) must have passed.",
  },
  {
    code: "quality.missing-prompt-checksum",
    label: "Prompt Checksum",
    severity: "Blocking",
    description: "The take must record a SHA-256 checksum of the exact prompt sent to the provider.",
    requireFlag: "require_prompt_checksum",
  },
  {
    code: "quality.missing-output-checksum",
    label: "Output Checksum",
    severity: "Blocking",
    description: "The take must record a SHA-256 checksum of the generated image bytes.",
    requireFlag: "require_output_checksum",
  },
  {
    code: "quality.missing-style-provenance",
    label: "Style Bible Provenance",
    severity: "Blocking",
    description: "The take's generation must record a resolved Style Bible id.",
    requireFlag: "require_style_bible",
  },
  {
    code: "quality.missing-appearance-provenance",
    label: "Appearance Bible Provenance",
    severity: "Blocking",
    description:
      "Portrait takes must record a resolved Character Appearance Bible id. Not " +
      "Applicable (not Blocking) for a Character's very first, bootstrap-phase " +
      "Turnaround -- no Appearance Bible can exist yet for artwork that will " +
      "become one (v1.16.2 -- Character Bootstrap Workflow).",
    requireFlag: "require_appearance_bible",
  },
  {
    code: "quality.missing-composition-provenance",
    label: "Composition Bible Provenance",
    severity: "Blocking",
    description: "The take's generation must record a resolved Composition Bible id.",
    requireFlag: "require_composition_bible",
  },
  {
    code: "quality.missing-provider-metadata",
    label: "Provider Metadata",
    severity: "Blocking",
    description: "The take must record provider metadata (never fabricated -- absent for providers that don't return any).",
  },
  {
    code: "quality.missing-media",
    label: "Published Media Exists",
    severity: "Blocking",
    description: "The generated image file must actually exist on disk at its recorded path.",
  },
  {
    code: "quality.no-external-provider-audit",
    label: "External Provider Audit Trail",
    severity: "Advisory",
    description: "Whether the provider recorded an external request id -- never blocks generation or approval on its own.",
  },
];

/** v1.4.0 -- "Artwork Quality Gate Foundation". Browse, author, and
 * preview `ArtworkQualityProfile` Canon records -- the governed
 * production contract every generated Artwork Take is checked
 * against (minimum resolution, allowed output formats, required
 * Style/Appearance/Composition Bible + checksum provenance). This is
 * not a creative-brief ingredient like the three Bibles above it in
 * the rail: `numeria_forge.artwork.prompt` never reads an
 * ArtworkQualityProfile, and nothing here feeds prompt text. Built on
 * the shared `components/bible/` layout, the same pattern every prior
 * Bible Studio (Style/Appearance/Composition) already uses -- "usage"
 * here means "which Artwork Takes were evaluated against this
 * profile," not "which takes were generated with it." */
export function QualityProfileStudio() {
  const [profiles, setProfiles] = useState<QualityProfileSummary[] | null>(null);
  const [listError, setListError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const [formats, setFormats] = useState<string[] | null>(null);
  const [formatsError, setFormatsError] = useState<string | null>(null);

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<QualityProfileDetail | null>(null);
  const [detailError, setDetailError] = useState<string | null>(null);

  const [draft, setDraft] = useState<QualityProfileGovernedFields | null>(null);
  const [creating, setCreating] = useState(false);
  const [saving, setSaving] = useState(false);
  const [publishing, setPublishing] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionNote, setActionNote] = useState<string | null>(null);

  function refreshList(selectAfter?: string) {
    setLoading(true);
    setListError(null);
    listQualityProfiles()
      .then((response) => {
        setProfiles(response);
        if (selectAfter) {
          setSelectedId(selectAfter);
        } else if (!selectedId && response.length > 0) {
          setSelectedId(response[0].id);
        }
      })
      .catch((error: Error) => setListError(error.message))
      .finally(() => setLoading(false));
  }

  useEffect(refreshList, []); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    getQualityFormats()
      .then((response) => setFormats(response.formats))
      .catch((error: Error) => setFormatsError(error.message));
  }, []);

  useEffect(() => {
    if (!selectedId || creating) {
      return;
    }
    let cancelled = false;
    setDetailError(null);
    setActionError(null);
    setActionNote(null);
    getQualityProfile(selectedId)
      .then((response) => {
        if (cancelled) return;
        setDetail(response);
        setDraft(fieldsFromDetail(response));
      })
      .catch((error: Error) => {
        if (!cancelled) setDetailError(error.message);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedId, creating]);

  function startCreate() {
    setCreating(true);
    setDetail(null);
    setDraft(emptyFields());
    setActionError(null);
    setActionNote(null);
  }

  function cancelCreate() {
    setCreating(false);
    setDraft(detail ? fieldsFromDetail(detail) : null);
  }

  function updateDraft<K extends keyof QualityProfileGovernedFields>(
    key: K,
    value: QualityProfileGovernedFields[K],
  ) {
    setDraft((current) => (current ? { ...current, [key]: value } : current));
  }

  async function handleSave() {
    if (!draft) return;
    setSaving(true);
    setActionError(null);
    setActionNote(null);
    try {
      if (creating) {
        const created = await createQualityProfile(draft);
        setCreating(false);
        refreshList(created.id);
        setActionNote(`Created ${created.id} as a draft.`);
      } else if (selectedId) {
        const updated = await updateQualityProfile(selectedId, draft);
        setDetail(updated);
        setDraft(fieldsFromDetail(updated));
        refreshList(selectedId);
        setActionNote("Saved.");
      }
    } catch (error) {
      setActionError((error as Error).message);
    } finally {
      setSaving(false);
    }
  }

  async function handlePublish() {
    if (!selectedId) return;
    setPublishing(true);
    setActionError(null);
    setActionNote(null);
    try {
      const updated = await publishQualityProfile(selectedId);
      setDetail(updated);
      setDraft(fieldsFromDetail(updated));
      refreshList(selectedId);
      setActionNote("Published -- status is now CANON.");
    } catch (error) {
      setActionError((error as Error).message);
    } finally {
      setPublishing(false);
    }
  }

  const railItems: BibleListItem[] = (profiles ?? []).map((profile) => ({
    id: profile.id,
    name: profile.name,
    status: profile.status,
    isDefault: profile.is_default,
    subtitle: null,
  }));

  const resolved: ResolvedArtworkQualityProfile | null = detail?.resolved ?? null;
  const resolvedFields: BibleResolvedField[] | null = resolved
    ? [
        { label: "Minimum Width", value: `${resolved.minimum_width}px` },
        { label: "Minimum Height", value: `${resolved.minimum_height}px` },
        { label: "Allowed Formats", value: resolved.allowed_formats.join(", ") },
        { label: "Require Style Bible", value: resolved.require_style_bible ? "Yes" : "No" },
        {
          label: "Require Appearance Bible",
          value: resolved.require_appearance_bible ? "Yes" : "No",
        },
        {
          label: "Require Composition Bible",
          value: resolved.require_composition_bible ? "Yes" : "No",
        },
        {
          label: "Require Prompt Checksum",
          value: resolved.require_prompt_checksum ? "Yes" : "No",
        },
        {
          label: "Require Output Checksum",
          value: resolved.require_output_checksum ? "Yes" : "No",
        },
      ]
    : null;

  const usageItems: BibleUsageItem[] = (detail?.usage ?? []).map((item) => ({
    id: item.take_id,
    label: item.label,
    status: item.status || "not evaluated",
    statusTone: usageStatusTone(item.status),
  }));

  return (
    <div className="quality-profile-studio">
      <BibleRail
        title="Quality"
        description="The governed production contract every generated Artwork Take is checked against: minimum resolution, allowed formats, and required Style/Appearance/Composition Bible + checksum provenance. Numeria verifying what it generated, not judging whether the art is good."
        items={railItems}
        selectedId={selectedId}
        isCreating={creating}
        loading={loading}
        error={listError}
        onSelect={(id) => {
          setCreating(false);
          setSelectedId(id);
        }}
        onCreate={startCreate}
      />

      <section className="quality-profile-detail">
        {formatsError && (
          <StatusMessage tone="danger">
            Could not load supported output formats: {formatsError}
          </StatusMessage>
        )}
        {detailError && <StatusMessage tone="danger">{detailError}</StatusMessage>}

        {!creating && !detail && !detailError && (
          <p className="quality-profile-status">
            Select a Quality Profile, or create a new one.
          </p>
        )}

        {draft && (creating || detail) && formats && (
          <>
            <header className="quality-profile-detail-header">
              <h2>{creating ? "New Quality Profile" : detail?.fields.name}</h2>
              <div className="quality-profile-detail-actions">
                {creating && (
                  <Button variant="ghost" onClick={cancelCreate}>
                    Cancel
                  </Button>
                )}
                <Button requires="canon.write" onClick={handleSave} disabled={saving || !draft.name}>
                  {saving ? "Saving..." : creating ? "Create Draft" : "Save"}
                </Button>
                {!creating && detail && detail.status !== "CANON" && (
                  <Button requires="canon.write"
                    variant="secondary"
                    onClick={handlePublish}
                    disabled={publishing || !detail.resolved}
                    title={
                      detail.resolved
                        ? undefined
                        : "Every governed field must resolve before publishing"
                    }
                  >
                    {publishing ? "Publishing..." : "Publish"}
                  </Button>
                )}
              </div>
            </header>

            {actionError && <StatusMessage tone="danger">{actionError}</StatusMessage>}
            {actionNote && <StatusMessage tone="success">{actionNote}</StatusMessage>}

            {!creating && detail && (
              <BibleMetadataPanel
                id={detail.id}
                status={detail.status}
                isDefault={detail.is_default}
                rows={[]}
              />
            )}

            <div className="quality-profile-form">
              <FormField label="Name" htmlFor="quality-name" required>
                <TextInput
                  id="quality-name"
                  value={draft.name}
                  onChange={(event) => updateDraft("name", event.target.value)}
                />
              </FormField>

              <FormField
                label="Active Default"
                htmlFor="quality-is-default"
                description="At most one CANON Quality Profile should be the Foundation's active default at a time."
              >
                <label className="quality-profile-checkbox-row">
                  <input
                    id="quality-is-default"
                    type="checkbox"
                    checked={draft.is_default}
                    onChange={(event) => updateDraft("is_default", event.target.checked)}
                  />
                  <span>Use as the Foundation's default Quality Profile</span>
                </label>
              </FormField>

              <div className="quality-profile-form-grid">
                <FormField
                  label="Minimum Width (px)"
                  htmlFor="quality-minimum-width"
                >
                  <input
                    id="quality-minimum-width"
                    type="number"
                    min={1}
                    className="numeria-text-input"
                    value={draft.minimum_width}
                    onChange={(event) =>
                      updateDraft("minimum_width", Number(event.target.value) || 0)
                    }
                  />
                </FormField>

                <FormField
                  label="Minimum Height (px)"
                  htmlFor="quality-minimum-height"
                >
                  <input
                    id="quality-minimum-height"
                    type="number"
                    min={1}
                    className="numeria-text-input"
                    value={draft.minimum_height}
                    onChange={(event) =>
                      updateDraft("minimum_height", Number(event.target.value) || 0)
                    }
                  />
                </FormField>
              </div>

              <FormField
                label="Allowed Formats"
                htmlFor="quality-allowed-formats"
                description="Output formats generation-time validation actually supports."
              >
                <div id="quality-allowed-formats" className="quality-profile-checklist">
                  {formats.map((option) => (
                    <label key={option} className="quality-profile-checkbox-row">
                      <input
                        type="checkbox"
                        checked={draft.allowed_formats.includes(option)}
                        onChange={() =>
                          updateDraft(
                            "allowed_formats",
                            toggleListValue(draft.allowed_formats, option),
                          )
                        }
                      />
                      <span>{option.toUpperCase()}</span>
                    </label>
                  ))}
                </div>
              </FormField>

              <FormField
                label="Required Provenance"
                htmlFor="quality-require-flags"
                description="Which production-contract elements a take must satisfy to pass this profile's quality gate."
              >
                <div id="quality-require-flags" className="quality-profile-checklist quality-profile-checklist-column">
                  {REQUIRE_FLAG_FIELDS.map(({ key, label, description }) => (
                    <label key={key} className="quality-profile-checkbox-row">
                      <input
                        type="checkbox"
                        checked={Boolean(draft[key])}
                        onChange={(event) => updateDraft(key, event.target.checked as never)}
                      />
                      <span>
                        {label}
                        <span className="quality-profile-checkbox-description"> -- {description}</span>
                      </span>
                    </label>
                  ))}
                </div>
              </FormField>
            </div>

            {/* v1.14.3 -- "Artwork Quality Evaluation Transparency".
                Read-only -- this is what the evaluator actually runs,
                not another editable field set. A check with a
                `requireFlag` only actually executes when that
                governed flag above is on; shown grayed out otherwise
                so this profile's real behavior stays honest. */}
            <div className="quality-profile-evaluated-checks">
              <h3>Evaluated Checks</h3>
              <p className="quality-profile-evaluated-checks-intro">
                Every check the automated evaluator actually runs against a generated take. A
                Blocking check failing produces "Quality Review Required"; an Advisory check never
                blocks generation or approval.
              </p>
              <ul className="quality-profile-checks-reference">
                {EVALUATED_CHECKS.map((check) => {
                  const active = !check.requireFlag || Boolean(draft[check.requireFlag]);
                  return (
                    <li
                      key={check.code}
                      className={active ? "" : "quality-profile-check-inactive"}
                    >
                      <span
                        className={`quality-profile-severity-badge quality-profile-severity-${check.severity.toLowerCase()}`}
                      >
                        {check.severity}
                      </span>
                      <span className="quality-profile-check-label">{check.label}</span>
                      <span className="quality-profile-check-description">{check.description}</span>
                      {!active && (
                        <span className="quality-profile-check-note">
                          (off -- this profile does not require this)
                        </span>
                      )}
                    </li>
                  );
                })}
              </ul>
            </div>

            {!creating && detail && (
              <>
                <BibleResolvedSpecificationPanel
                  fields={resolvedFields}
                  resolutionError={detail.resolution_error}
                  version={detail.resolved?.version}
                  unresolvedHint="Not yet resolvable -- every governed field must be filled in and status must be CANON."
                />
                <BibleDiagnosticsPanel warnings={detail.validation_warnings} />
                <BibleUsagePanel
                  items={usageItems}
                  emptyMessage="No Artwork Takes have been evaluated against this Quality Profile yet."
                />
              </>
            )}
          </>
        )}
      </section>
    </div>
  );
}

export default QualityProfileStudio;
