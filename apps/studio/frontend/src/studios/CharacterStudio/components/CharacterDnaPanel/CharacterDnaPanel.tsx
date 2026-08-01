import { useEffect, useState } from "react";

import {
  approveCharacterDna,
  createCharacterDna,
  createDnaRevision,
  getDnaForCharacter,
  getDnaVocabulary,
  updateCharacterDna,
  validateDnaApproval,
} from "../../../../api/characterDna";
import type {
  ApprovalDiagnostic,
  CharacterDnaDetail,
  CharacterDnaGovernedFields,
  CharacterDnaVocabulary,
} from "../../../../api/characterDna";

import { Badge, Button, Card, FormField, StatusMessage, TextArea, TextInput } from "../../../../components/ui";

import { useAuth } from "../../../../hooks";

import "./CharacterDnaPanel.css";

/** v2.7.1 -- "Character DNA Studio UI". Exposes the real v2.7.0
 * backend (`numeria_forge.character_dna` resolver/workflow/
 * readiness/identity_lock) inside Character Studio: inspect, author,
 * approve, revise, and understand readiness for a hero's Character
 * DNA record -- never a second, frontend-only model of any of those
 * concepts. Every value rendered here traces to a real
 * `CharacterDnaDetail` field from `/api/character-dna`. */

export interface CharacterDnaPanelProps {
  characterId: string;
  characterName: string;
  onChanged?: () => void;
}

//: The ten Task-2 `LOCKED_FIELDS` (`numeria_forge.character_dna.
//: identity_lock.LOCKED_FIELDS`), keyed the way this panel's own
//: field sections are keyed (`biology`/`appearance` merged into
//: `biological_visual`) -- see `app.services.character_dna_service.
//: _blocks_for_write()`'s own mirrored split.
const LOCKED_UI_KEYS = new Set<string>([
  "identity.mathematical_symbol",
  "identity.galaxy",
  "identity.constellation",
  "biological_visual.species",
  "biological_visual.gender",
  "biological_visual.ethnicity",
  "biological_visual.age_category",
  "biological_visual.approximate_age",
  "biological_visual.skin_tone",
  "biological_visual.height",
]);

const LOCKED_EXPLANATION =
  "This field is protected because this Character DNA record is published (CANON). Changing it requires creating a Character DNA Revision.";

function emptyFields(characterId: string): CharacterDnaGovernedFields {
  return {
    name: "",
    character_id: characterId,
    identity: {
      canonical_name: "",
      alias: "",
      hero_title: "",
      role: "",
      mathematical_domain: "",
      galaxy: "",
      constellation: "",
      mathematical_symbol: "",
      core_mission: "",
      archetype: "",
    },
    biological_visual: {
      species: "",
      gender: "",
      ethnicity: "",
      age_category: "",
      approximate_age: "",
      distinctive_features: [],
      height: "",
      body_build: "",
      skin_tone: "",
      hair_color: "",
      hair_style: "",
      eye_color: "",
      facial_hair: "",
    },
    clothing: {
      signature_outfit: "",
      primary_colors: [],
      secondary_colors: [],
      footwear: "",
      accessories: [],
      symbols: [],
      jewelry: [],
      cape: "",
      hat: "",
      weapons: [],
      mathematical_artifact: "",
    },
    personality: {
      core_personality: "",
      strengths: [],
      weaknesses: [],
      leadership_style: "",
      speech_style: "",
      humor: "",
      emotional_tone: "",
      motivation: "",
      fear: "",
      greatest_goal: "",
    },
  };
}

function cleanedFields(fields: CharacterDnaGovernedFields): CharacterDnaGovernedFields {
  const cleanList = (values: string[]) => values.map((v) => v.trim()).filter(Boolean);
  return {
    ...fields,
    biological_visual: {
      ...fields.biological_visual,
      distinctive_features: cleanList(fields.biological_visual.distinctive_features),
    },
    clothing: {
      ...fields.clothing,
      primary_colors: cleanList(fields.clothing.primary_colors),
      secondary_colors: cleanList(fields.clothing.secondary_colors),
      accessories: cleanList(fields.clothing.accessories),
      symbols: cleanList(fields.clothing.symbols),
      jewelry: cleanList(fields.clothing.jewelry),
      weapons: cleanList(fields.clothing.weapons),
    },
    personality: {
      ...fields.personality,
      strengths: cleanList(fields.personality.strengths),
      weaknesses: cleanList(fields.personality.weaknesses),
    },
  };
}

function statusLabel(status: string): string {
  if (status === "CANON") return "Approved";
  if (status === "DRAFT") return "Draft";
  return status || "Unknown";
}

function statusTone(status: string): "success" | "neutral" {
  return status === "CANON" ? "success" : "neutral";
}

export default function CharacterDnaPanel({
  characterId,
  characterName,
  onChanged,
}: CharacterDnaPanelProps) {
  const { user } = useAuth();

  const [dna, setDna] = useState<CharacterDnaDetail | null>(null);
  const [fields, setFields] = useState<CharacterDnaGovernedFields | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);

  const [vocabulary, setVocabulary] = useState<CharacterDnaVocabulary | null>(null);

  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [saveSuccess, setSaveSuccess] = useState(false);
  const [dirty, setDirty] = useState(false);

  const [approveOpen, setApproveOpen] = useState(false);
  const [approving, setApproving] = useState(false);
  const [approveDiagnostics, setApproveDiagnostics] = useState<ApprovalDiagnostic[]>([]);
  const [approvedByInput, setApprovedByInput] = useState("");
  const [changeSummaryInput, setChangeSummaryInput] = useState("");
  const [makeDefaultInput, setMakeDefaultInput] = useState(true);

  const [revisionOpen, setRevisionOpen] = useState(false);
  const [revisioning, setRevisioning] = useState(false);
  const [revisionReason, setRevisionReason] = useState("");

  const [rawOpen, setRawOpen] = useState(false);

  useEffect(() => {
    getDnaVocabulary().then(setVocabulary).catch(() => setVocabulary(null));
  }, []);

  useEffect(() => {
    setApprovedByInput(user?.display_name ?? "");
  }, [user]);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    setDna(null);
    setFields(null);
    setDirty(false);
    setApproveOpen(false);
    setRevisionOpen(false);

    getDnaForCharacter(characterId)
      .then((detail) => {
        if (cancelled) return;
        setDna(detail);
        setFields(detail ? detail.fields : null);
      })
      .catch((err) => {
        if (cancelled) return;
        setError(err instanceof Error ? err.message : String(err));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [characterId]);

  async function handleCreate() {
    setCreating(true);
    setError(null);
    try {
      const detail = await createCharacterDna(characterId, `${characterName} -- Character DNA`);
      setDna(detail);
      setFields(detail.fields);
      onChanged?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setCreating(false);
    }
  }

  function patchSection<K extends "identity" | "biological_visual" | "clothing" | "personality">(
    section: K,
    patch: Partial<CharacterDnaGovernedFields[K]>,
  ) {
    setFields((current) => {
      const base = current ?? emptyFields(characterId);
      return { ...base, [section]: { ...base[section], ...patch } };
    });
    setDirty(true);
    setSaveSuccess(false);
  }

  async function handleSaveDraft() {
    if (!dna || !fields) return;
    setSaving(true);
    setSaveError(null);
    try {
      const updated = await updateCharacterDna(dna.id, cleanedFields(fields));
      setDna(updated);
      setFields(updated.fields);
      setDirty(false);
      setSaveSuccess(true);
      onChanged?.();
    } catch (err) {
      setSaveError(err instanceof Error ? err.message : String(err));
    } finally {
      setSaving(false);
    }
  }

  async function openApprove() {
    if (!dna) return;
    setApproveOpen(true);
    try {
      setApproveDiagnostics(await validateDnaApproval(dna.id));
    } catch {
      setApproveDiagnostics([]);
    }
  }

  async function handleApprove() {
    if (!dna) return;
    setApproving(true);
    setSaveError(null);
    try {
      const updated = await approveCharacterDna(
        dna.id,
        approvedByInput || "Studio User",
        changeSummaryInput || undefined,
        makeDefaultInput,
      );
      setDna(updated);
      setFields(updated.fields);
      setApproveOpen(false);
      onChanged?.();
    } catch (err) {
      setSaveError(err instanceof Error ? err.message : String(err));
    } finally {
      setApproving(false);
    }
  }

  async function handleCreateRevision() {
    if (!dna) return;
    setRevisioning(true);
    setSaveError(null);
    try {
      const revision = await createDnaRevision(dna.id, revisionReason || undefined, user?.display_name);
      setDna(revision);
      setFields(revision.fields);
      setRevisionOpen(false);
      setRevisionReason("");
      onChanged?.();
    } catch (err) {
      setSaveError(err instanceof Error ? err.message : String(err));
    } finally {
      setRevisioning(false);
    }
  }

  if (loading) {
    return (
      <Card title="Character DNA" description="Resolving this hero's Character DNA record…">
        <StatusMessage tone="info">Loading Character DNA…</StatusMessage>
      </Card>
    );
  }

  if (error) {
    return (
      <Card title="Character DNA">
        <StatusMessage tone="danger" title="Couldn't load Character DNA">
          {error}
        </StatusMessage>
      </Card>
    );
  }

  if (!dna || !fields) {
    return (
      <Card
        title="Character DNA"
        description="The authoritative identity record every downstream creative system reads from."
      >
        <div className="dna-empty-state">
          <p className="dna-empty-state-lede">
            Character DNA has not been created for this hero.
          </p>
          <p className="dna-empty-state-detail">
            Character DNA defines the canonical identity used by Artwork, Animation,
            Voice, Stories, and Cosmos.
          </p>
          <Button onClick={() => void handleCreate()} disabled={creating}>
            {creating ? "Creating…" : "Create Character DNA"}
          </Button>
        </div>
      </Card>
    );
  }

  const locked = (section: string, field: string) =>
    dna.identity_locked && LOCKED_UI_KEYS.has(`${section}.${field}`);

  function textRow(
    section: "identity" | "biological_visual" | "clothing" | "personality",
    field: string,
    label: string,
    value: string,
    onChange: (value: string) => void,
    options?: { multiline?: boolean; choices?: string[] },
  ) {
    if (locked(section, field)) {
      return (
        <FormField label={label} action={<Badge tone="warning">Locked</Badge>}>
          <p className="dna-locked-value">{value || "—"}</p>
          <p className="dna-locked-explanation">{LOCKED_EXPLANATION}</p>
        </FormField>
      );
    }
    if (options?.choices) {
      return (
        <FormField label={label}>
          <select
            className="dna-select"
            value={value}
            onChange={(event) => onChange(event.target.value)}
          >
            <option value="">— Select —</option>
            {options.choices.map((choice) => (
              <option key={choice} value={choice}>
                {choice}
              </option>
            ))}
          </select>
        </FormField>
      );
    }
    if (options?.multiline) {
      return (
        <FormField label={label}>
          <TextArea value={value} onChange={(event) => onChange(event.target.value)} rows={3} />
        </FormField>
      );
    }
    return (
      <FormField label={label}>
        <TextInput value={value} onChange={(event) => onChange(event.target.value)} />
      </FormField>
    );
  }

  function listRow(
    section: "biological_visual" | "clothing" | "personality",
    field: string,
    label: string,
    value: string[],
    onChange: (value: string[]) => void,
  ) {
    if (locked(section, field)) {
      return (
        <FormField label={label} action={<Badge tone="warning">Locked</Badge>}>
          <p className="dna-locked-value">{value.filter(Boolean).join(", ") || "—"}</p>
          <p className="dna-locked-explanation">{LOCKED_EXPLANATION}</p>
        </FormField>
      );
    }
    return (
      <FormField label={label} description="One item per line.">
        <TextArea
          value={value.join("\n")}
          onChange={(event) => onChange(event.target.value.split("\n"))}
          rows={Math.max(2, value.length || 1)}
        />
      </FormField>
    );
  }

  return (
    <div className="dna-panel">
      <Card
        title="Character DNA"
        description={dna.id}
        action={
          <div className="dna-header-actions">
            {dna.status === "DRAFT" && (
              <Button variant="secondary" onClick={() => void openApprove()}>
                Approve
              </Button>
            )}
            {dna.status === "CANON" && (
              <Button variant="secondary" onClick={() => setRevisionOpen((open) => !open)}>
                Create Revision
              </Button>
            )}
          </div>
        }
      >
        <div className="dna-governance-row">
          <span>
            Status: <Badge tone={statusTone(dna.status)}>{statusLabel(dna.status)}</Badge>
          </span>
          <span>Revision: {dna.revision}</span>
          <span>Default DNA: {dna.is_default ? "Yes" : "No"}</span>
          <span>
            Identity Lock:{" "}
            <Badge tone={dna.identity_locked ? "warning" : "neutral"}>
              {dna.identity_locked ? "Active" : "Inactive"}
            </Badge>
          </span>
        </div>

        {dna.approval && (
          <p className="dna-approval-line">
            Approved by {dna.approval.approved_by} on {dna.approval.approved_at}
            {dna.approval.change_summary ? ` -- ${dna.approval.change_summary}` : ""}
          </p>
        )}

        {dna.validation_warnings.length > 0 && (
          <StatusMessage tone="warning" title="Validation warnings">
            <ul className="dna-warning-list">
              {dna.validation_warnings.map((warning) => (
                <li key={warning}>{warning}</li>
              ))}
            </ul>
          </StatusMessage>
        )}
      </Card>

      {approveOpen && (
        <Card title="Approve Character DNA" description="Validates first, then transitions this record from Draft to CANON.">
          {approveDiagnostics.length > 0 ? (
            <StatusMessage tone="danger" title="Cannot approve yet">
              <ul className="dna-warning-list">
                {approveDiagnostics.map((diagnostic) => (
                  <li key={diagnostic.code}>{diagnostic.message}</li>
                ))}
              </ul>
            </StatusMessage>
          ) : (
            <StatusMessage tone="success">Every governed field required for approval is filled in.</StatusMessage>
          )}

          {dna.existing_default && (
            <StatusMessage tone="warning" title="Replaces the current default">
              {dna.existing_default.name} is currently the default Character DNA for this hero. Approving
              this record as the default will replace it.
            </StatusMessage>
          )}

          <FormField label="Approved by">
            <TextInput value={approvedByInput} onChange={(event) => setApprovedByInput(event.target.value)} />
          </FormField>
          <FormField label="Change summary" description="Optional.">
            <TextArea value={changeSummaryInput} onChange={(event) => setChangeSummaryInput(event.target.value)} rows={2} />
          </FormField>
          <label className="dna-checkbox-row">
            <input
              type="checkbox"
              checked={makeDefaultInput}
              onChange={(event) => setMakeDefaultInput(event.target.checked)}
            />
            Set as the default Character DNA for this hero
          </label>

          <div className="dna-dialog-actions">
            <Button
              onClick={() => void handleApprove()}
              disabled={approving || approveDiagnostics.length > 0}
            >
              {approving ? "Approving…" : "Approve"}
            </Button>
            <Button variant="ghost" onClick={() => setApproveOpen(false)}>
              Cancel
            </Button>
          </div>
        </Card>
      )}

      {revisionOpen && (
        <Card title="Create Character DNA Revision" description="Preserves this CANON record untouched and opens a new Draft seeded from it.">
          <FormField label="Reason for revision" description="Optional.">
            <TextArea value={revisionReason} onChange={(event) => setRevisionReason(event.target.value)} rows={2} />
          </FormField>
          <div className="dna-dialog-actions">
            <Button onClick={() => void handleCreateRevision()} disabled={revisioning}>
              {revisioning ? "Creating…" : "Create Revision"}
            </Button>
            <Button variant="ghost" onClick={() => setRevisionOpen(false)}>
              Cancel
            </Button>
          </div>
        </Card>
      )}

      {saveError && (
        <StatusMessage tone="danger" title="Save failed">
          {saveError}
        </StatusMessage>
      )}

      <Card title="Canon Identity" description="Who this hero is, canonically.">
        <div className="dna-field-grid">
          {textRow("identity", "canonical_name", "Canonical Name", fields.identity.canonical_name, (v) =>
            patchSection("identity", { canonical_name: v }),
          )}
          {textRow("identity", "alias", "Alias", fields.identity.alias, (v) => patchSection("identity", { alias: v }))}
          {textRow("identity", "hero_title", "Hero Title", fields.identity.hero_title, (v) =>
            patchSection("identity", { hero_title: v }),
          )}
          {textRow("identity", "role", "Role", fields.identity.role, (v) => patchSection("identity", { role: v }))}
          {textRow(
            "identity",
            "mathematical_domain",
            "Mathematical Domain",
            fields.identity.mathematical_domain,
            (v) => patchSection("identity", { mathematical_domain: v }),
          )}
          {textRow("identity", "galaxy", "Galaxy", fields.identity.galaxy, (v) => patchSection("identity", { galaxy: v }))}
          {textRow("identity", "constellation", "Constellation", fields.identity.constellation, (v) =>
            patchSection("identity", { constellation: v }),
          )}
          {textRow(
            "identity",
            "mathematical_symbol",
            "Mathematical Symbol",
            fields.identity.mathematical_symbol,
            (v) => patchSection("identity", { mathematical_symbol: v }),
          )}
          {textRow("identity", "archetype", "Archetype", fields.identity.archetype, (v) =>
            patchSection("identity", { archetype: v }),
          )}
        </div>
        {textRow("identity", "core_mission", "Core Mission", fields.identity.core_mission, (v) =>
          patchSection("identity", { core_mission: v }),
          { multiline: true },
        )}
      </Card>

      <Card title="Biological & Visual Identity" description="Species, demographics, and physical appearance.">
        <div className="dna-field-grid">
          {textRow(
            "biological_visual",
            "species",
            "Species",
            fields.biological_visual.species,
            (v) => patchSection("biological_visual", { species: v }),
            { choices: vocabulary?.species },
          )}
          {textRow(
            "biological_visual",
            "gender",
            "Gender",
            fields.biological_visual.gender,
            (v) => patchSection("biological_visual", { gender: v }),
            { choices: vocabulary?.gender },
          )}
          {textRow(
            "biological_visual",
            "ethnicity",
            "Ethnicity",
            fields.biological_visual.ethnicity,
            (v) => patchSection("biological_visual", { ethnicity: v }),
            { choices: vocabulary?.ethnicity },
          )}
          {textRow(
            "biological_visual",
            "age_category",
            "Age Category",
            fields.biological_visual.age_category,
            (v) => patchSection("biological_visual", { age_category: v }),
            { choices: vocabulary?.age_category },
          )}
          {textRow(
            "biological_visual",
            "approximate_age",
            "Approximate Age",
            fields.biological_visual.approximate_age,
            (v) => patchSection("biological_visual", { approximate_age: v }),
          )}
          {textRow("biological_visual", "height", "Height", fields.biological_visual.height, (v) =>
            patchSection("biological_visual", { height: v }),
          )}
          {textRow(
            "biological_visual",
            "body_build",
            "Body Build",
            fields.biological_visual.body_build,
            (v) => patchSection("biological_visual", { body_build: v }),
          )}
          {textRow("biological_visual", "skin_tone", "Skin Tone", fields.biological_visual.skin_tone, (v) =>
            patchSection("biological_visual", { skin_tone: v }),
          )}
          {textRow(
            "biological_visual",
            "hair_color",
            "Hair Color",
            fields.biological_visual.hair_color,
            (v) => patchSection("biological_visual", { hair_color: v }),
          )}
          {textRow(
            "biological_visual",
            "hair_style",
            "Hair Style",
            fields.biological_visual.hair_style,
            (v) => patchSection("biological_visual", { hair_style: v }),
          )}
          {textRow("biological_visual", "eye_color", "Eye Color", fields.biological_visual.eye_color, (v) =>
            patchSection("biological_visual", { eye_color: v }),
          )}
          {textRow(
            "biological_visual",
            "facial_hair",
            "Facial Hair",
            fields.biological_visual.facial_hair,
            (v) => patchSection("biological_visual", { facial_hair: v }),
          )}
        </div>
        {listRow(
          "biological_visual",
          "distinctive_features",
          "Distinctive Features",
          fields.biological_visual.distinctive_features,
          (v) => patchSection("biological_visual", { distinctive_features: v }),
        )}
      </Card>

      <Card title="Clothing Identity" description="Signature outfit, colors, and props.">
        {textRow("clothing", "signature_outfit", "Signature Outfit", fields.clothing.signature_outfit, (v) =>
          patchSection("clothing", { signature_outfit: v }),
          { multiline: true },
        )}
        <div className="dna-field-grid">
          {textRow("clothing", "footwear", "Footwear", fields.clothing.footwear, (v) =>
            patchSection("clothing", { footwear: v }),
          )}
          {textRow("clothing", "cape", "Cape", fields.clothing.cape, (v) => patchSection("clothing", { cape: v }))}
          {textRow("clothing", "hat", "Hat", fields.clothing.hat, (v) => patchSection("clothing", { hat: v }))}
        </div>
        {textRow(
          "clothing",
          "mathematical_artifact",
          "Mathematical Artifact",
          fields.clothing.mathematical_artifact,
          (v) => patchSection("clothing", { mathematical_artifact: v }),
          { multiline: true },
        )}
        {listRow("clothing", "primary_colors", "Primary Colors", fields.clothing.primary_colors, (v) =>
          patchSection("clothing", { primary_colors: v }),
        )}
        {listRow("clothing", "secondary_colors", "Secondary Colors", fields.clothing.secondary_colors, (v) =>
          patchSection("clothing", { secondary_colors: v }),
        )}
        {listRow("clothing", "accessories", "Accessories", fields.clothing.accessories, (v) =>
          patchSection("clothing", { accessories: v }),
        )}
        {listRow("clothing", "symbols", "Symbols", fields.clothing.symbols, (v) =>
          patchSection("clothing", { symbols: v }),
        )}
        {listRow("clothing", "jewelry", "Jewelry", fields.clothing.jewelry, (v) =>
          patchSection("clothing", { jewelry: v }),
        )}
        {listRow("clothing", "weapons", "Weapons", fields.clothing.weapons, (v) =>
          patchSection("clothing", { weapons: v }),
        )}
      </Card>

      <Card title="Personality DNA" description="Voice, motivation, and emotional character.">
        {textRow("personality", "core_personality", "Core Personality", fields.personality.core_personality, (v) =>
          patchSection("personality", { core_personality: v }),
          { multiline: true },
        )}
        <div className="dna-field-grid">
          {textRow(
            "personality",
            "leadership_style",
            "Leadership Style",
            fields.personality.leadership_style,
            (v) => patchSection("personality", { leadership_style: v }),
          )}
          {textRow("personality", "speech_style", "Speech Style", fields.personality.speech_style, (v) =>
            patchSection("personality", { speech_style: v }),
          )}
          {textRow("personality", "humor", "Humor", fields.personality.humor, (v) =>
            patchSection("personality", { humor: v }),
          )}
          {textRow(
            "personality",
            "emotional_tone",
            "Emotional Tone",
            fields.personality.emotional_tone,
            (v) => patchSection("personality", { emotional_tone: v }),
          )}
        </div>
        {textRow("personality", "motivation", "Motivation", fields.personality.motivation, (v) =>
          patchSection("personality", { motivation: v }),
          { multiline: true },
        )}
        {textRow("personality", "fear", "Fear", fields.personality.fear, (v) =>
          patchSection("personality", { fear: v }),
          { multiline: true },
        )}
        {textRow("personality", "greatest_goal", "Greatest Goal", fields.personality.greatest_goal, (v) =>
          patchSection("personality", { greatest_goal: v }),
          { multiline: true },
        )}
        {listRow("personality", "strengths", "Strengths", fields.personality.strengths, (v) =>
          patchSection("personality", { strengths: v }),
        )}
        {listRow("personality", "weaknesses", "Weaknesses", fields.personality.weaknesses, (v) =>
          patchSection("personality", { weaknesses: v }),
        )}
      </Card>

      <div className="dna-save-bar">
        <Button onClick={() => void handleSaveDraft()} disabled={saving || !dirty}>
          {saving ? "Saving…" : "Save Draft"}
        </Button>
        {saveSuccess && !dirty && <span className="dna-save-success">Saved.</span>}
      </div>

      <Card
        title="Character DNA Readiness"
        description={`Generation readiness: ${dna.readiness.generation_ready_pct}%`}
      >
        <div className="dna-readiness-grid">
          <div className="dna-readiness-row">
            <span>Canon Identity</span>
            <span>{dna.readiness.identity_pct}%</span>
          </div>
          <div className="dna-readiness-row">
            <span>Biological &amp; Visual Identity</span>
            <span>{dna.readiness.appearance_pct}%</span>
          </div>
          <div className="dna-readiness-row">
            <span>Clothing Identity</span>
            <span>{dna.readiness.clothing_pct}%</span>
          </div>
          <div className="dna-readiness-row">
            <span>Personality DNA</span>
            <span>{dna.readiness.personality_pct}%</span>
          </div>
          <div className="dna-readiness-row">
            <span>Voice Defaults</span>
            <span>{dna.readiness.voice_defaults_status}</span>
          </div>
          <div className="dna-readiness-row">
            <span>Governance</span>
            <span>
              <Badge tone={statusTone(dna.status)}>{statusLabel(dna.status)}</Badge>
            </span>
          </div>
        </div>

        {dna.readiness.missing.length > 0 && (
          <ul className="dna-missing-list">
            {dna.readiness.missing.map((message) => (
              <li key={message}>{message}</li>
            ))}
          </ul>
        )}

        <StatusMessage tone={dna.readiness.missing.length > 0 ? "warning" : "success"} title="Next recommended action">
          {dna.readiness.next_action}
        </StatusMessage>

        <h4 className="dna-section-heading">Downstream Integration</h4>
        <ul className="dna-integration-list">
          {dna.downstream_integration.map((item) => (
            <li key={item.label}>
              <span className="dna-integration-label">{item.label}</span>
              <Badge
                tone={
                  item.status === "Active"
                    ? "success"
                    : item.status === "Partial"
                      ? "warning"
                      : "neutral"
                }
              >
                {item.status}
              </Badge>
              <p className="dna-integration-detail">{item.detail}</p>
            </li>
          ))}
        </ul>

        <Button variant="ghost" onClick={() => setRawOpen((open) => !open)}>
          {rawOpen ? "Hide Canon Record" : "View Canon Record"}
        </Button>
        {rawOpen && (
          <pre className="dna-raw-json">{JSON.stringify(dna.raw_data, null, 2)}</pre>
        )}
      </Card>
    </div>
  );
}
