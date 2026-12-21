import { useEffect, useState, type ReactNode } from "react";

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
} from "../../../../api/characterDna";

import {
  Badge,
  Button,
  Card,
  ChipPicker,
  ColorSwatchPicker,
  FormField,
  LevelSlider,
  ProgressRing,
  StatusMessage,
  TagChipList,
  TextArea,
  TextInput,
} from "../../../../components/ui";

import { useAuth } from "../../../../hooks";

import {
  ARTIFACT_LIBRARY,
  FALLBACK_VOCABULARY,
  WARDROBE_COLOR_PALETTE,
  checklistLabel,
  isRecordEmpty,
  sectionChecklist,
  summarizeBiological,
  summarizeClothing,
  summarizeIdentity,
  summarizePersonality,
  suggestCharacterDnaFields,
} from "./characterDnaProfile";
import WardrobeArchetypePicker from "./WardrobeArchetypePicker";
import WardrobePreview from "./WardrobePreview";

import "./CharacterDnaPanel.css";

/** v2.7.1 -- "Character DNA Studio UI"; redesigned v2.8.0 --
 * "Character DNA Structured Authoring". Exposes the real v2.7.0
 * backend (`numeria_forge.character_dna` resolver/workflow/
 * readiness/identity_lock) inside Character Studio: inspect, author,
 * approve, revise, and understand readiness for a hero's Character
 * DNA record -- never a second, frontend-only model of any of those
 * concepts. Every value rendered here traces to a real
 * `CharacterDnaDetail` field from `/api/character-dna`.
 *
 * v2.8.0 rebuilds the authoring surface around structured choices
 * first, free text second -- summary cards with a focused Edit
 * panel instead of one long form, chip/slider pickers for every
 * field this release turned governed-but-not-enforced, a wardrobe
 * archetype picker for `signature_outfit`, tag editors for every
 * list field, an encouraging section checklist instead of an
 * upfront "missing fields" wall, a rule-based "Generate Suggested
 * DNA" fill, and an optional five-step Guided Setup wizard for a
 * freshly-created record. See docs/architecture/CHARACTER_DNA.md's
 * v2.8.0 section for the full "why." */

export interface CharacterDnaPanelProps {
  characterId: string;
  characterName: string;
  /** v3.6.0 -- "Hero Wardrobe". The same per-character accent hex
   * `getEntityAccent()` already derives for the Hero Banner and
   * Relationship Galaxy -- passed through so `WardrobePreview` has a
   * sensible body-silhouette color before any wardrobe colors have
   * been chosen, instead of a generic gray. Optional: falls back to
   * gray if the caller doesn't have a Character entity handy. */
  characterAccent?: string;
  onChanged?: () => void;
}

type SectionKey = "identity" | "biological_visual" | "clothing" | "personality";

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

const WIZARD_STEPS: { key: SectionKey | "review"; title: string; subtitle: string }[] = [
  { key: "identity", title: "Who are they?", subtitle: "Canon Identity" },
  { key: "biological_visual", title: "What do they look like?", subtitle: "Biological & Visual Identity" },
  { key: "clothing", title: "How do they dress?", subtitle: "Hero Wardrobe" },
  { key: "personality", title: "How do they behave?", subtitle: "Personality DNA" },
  { key: "review", title: "Review Character DNA", subtitle: "Save when it's ready" },
];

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

function checklistTone(state: "ready" | "in-progress" | "empty"): "success" | "warning" | "neutral" {
  if (state === "ready") return "success";
  if (state === "in-progress") return "warning";
  return "neutral";
}

export default function CharacterDnaPanel({
  characterId,
  characterName,
  characterAccent,
  onChanged,
}: CharacterDnaPanelProps) {
  const { user } = useAuth();

  const [dna, setDna] = useState<CharacterDnaDetail | null>(null);
  const [fields, setFields] = useState<CharacterDnaGovernedFields | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);

  const [vocabulary, setVocabulary] = useState(FALLBACK_VOCABULARY);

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
  const [detailOpen, setDetailOpen] = useState(false);

  const [editingSection, setEditingSection] = useState<SectionKey | null>(null);
  const [guided, setGuided] = useState(false);
  const [wizardStep, setWizardStep] = useState(0);

  // v3.6.0 -- "Hero Wardrobe". Progressive disclosure: Cape/Hat/
  // Footwear/Accessories start collapsed to a "+ Add" row and only
  // show their editor once the author opts in (or the field already
  // has a value); Jewelry/Weapons live behind one more "Advanced
  // Details" toggle, since most heroes won't have either.
  const [expandedEquipment, setExpandedEquipment] = useState<Set<string>>(new Set());
  const [advancedOpen, setAdvancedOpen] = useState(false);

  function toggleEquipment(key: string) {
    setExpandedEquipment((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  }

  useEffect(() => {
    getDnaVocabulary()
      .then(setVocabulary)
      .catch(() => setVocabulary(FALLBACK_VOCABULARY));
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
    setEditingSection(null);
    setGuided(false);
    setWizardStep(0);

    getDnaForCharacter(characterId)
      .then((detail) => {
        if (cancelled) return;
        setDna(detail);
        setFields(detail ? detail.fields : null);
        if (detail && isRecordEmpty(detail.fields) && detail.status === "DRAFT") {
          setGuided(true);
        }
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
      setGuided(true);
      setWizardStep(0);
      onChanged?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setCreating(false);
    }
  }

  function patchSection<K extends SectionKey>(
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

  function handleGenerateSuggestions() {
    setFields((current) => {
      const base = current ?? emptyFields(characterId);
      return suggestCharacterDnaFields(base);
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
      setGuided(false);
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
          <Button requires="canon.write" onClick={() => void handleCreate()} disabled={creating}>
            {creating ? "Creating…" : "Create Character DNA"}
          </Button>
        </div>
      </Card>
    );
  }

  const locked = (section: string, field: string) =>
    dna.identity_locked && LOCKED_UI_KEYS.has(`${section}.${field}`);

  function lockedRow(label: string, displayValue: string) {
    return (
      <FormField label={label} action={<Badge tone="warning">Locked</Badge>}>
        <p className="dna-locked-value">{displayValue || "—"}</p>
        <p className="dna-locked-explanation">{LOCKED_EXPLANATION}</p>
      </FormField>
    );
  }

  function textField(
    section: SectionKey,
    field: string,
    label: string,
    value: string,
    onChange: (value: string) => void,
    options?: { multiline?: boolean },
  ) {
    if (locked(section, field)) return lockedRow(label, value);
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

  function chipField(
    section: SectionKey,
    field: string,
    label: string,
    value: string,
    onChange: (value: string) => void,
    options: string[],
    customPlaceholder?: string,
  ) {
    if (locked(section, field)) return lockedRow(label, value);
    return (
      <FormField label={label}>
        <ChipPicker options={options} value={value} onChange={onChange} customPlaceholder={customPlaceholder} />
      </FormField>
    );
  }

  function sliderField(
    section: SectionKey,
    field: string,
    label: string,
    value: string,
    onChange: (value: string) => void,
    options: string[],
  ) {
    if (locked(section, field)) return lockedRow(label, value);
    return (
      <FormField label={label}>
        <LevelSlider options={options} value={value} onChange={onChange} />
      </FormField>
    );
  }

  function tagField(
    section: SectionKey,
    field: string,
    label: string,
    values: string[],
    onChange: (values: string[]) => void,
    colorSwatch = false,
  ) {
    if (locked(section, field)) return lockedRow(label, values.filter(Boolean).join(", "));
    return (
      <FormField label={label}>
        <TagChipList values={values} onChange={onChange} colorSwatch={colorSwatch} />
      </FormField>
    );
  }

  // v3.6.0 -- "Hero Wardrobe". Cape/Hat/Footwear start collapsed to a
  // single "+ Add" row -- "most heroes won't have jewelry or weapons
  // [...] don't show those fields immediately" applied one tier
  // earlier, since most heroes also don't need all three of these
  // filled in at once. A field with a value shows that value inline
  // with an "Edit" action instead of reopening the empty-state row.
  function equipmentRow(
    field: "cape" | "hat" | "footwear",
    icon: string,
    label: string,
    value: string,
    onChange: (value: string) => void,
    storyHint?: string,
  ) {
    if (locked("clothing", field)) return lockedRow(label, value);
    const isOpen = expandedEquipment.has(field);
    if (!isOpen && !value.trim()) {
      return (
        <div className="wardrobe-equipment-row" key={field}>
          <span className="wardrobe-equipment-icon" aria-hidden="true">
            {icon}
          </span>
          <span className="wardrobe-equipment-label">{label}</span>
          <Button variant="ghost" onClick={() => toggleEquipment(field)}>
            + Add
          </Button>
        </div>
      );
    }
    if (!isOpen && value.trim()) {
      return (
        <div className="wardrobe-equipment-row" key={field}>
          <span className="wardrobe-equipment-icon" aria-hidden="true">
            {icon}
          </span>
          <span className="wardrobe-equipment-label">{label}</span>
          <span className="wardrobe-equipment-value">{value}</span>
          <Button variant="ghost" onClick={() => toggleEquipment(field)}>
            Edit
          </Button>
        </div>
      );
    }
    return (
      <div className="wardrobe-equipment-row wardrobe-equipment-row-open" key={field}>
        <FormField
          label={`${icon} ${label}`}
          description={storyHint}
          action={
            <Button variant="ghost" onClick={() => toggleEquipment(field)}>
              Done
            </Button>
          }
        >
          <TextInput value={value} onChange={(event) => onChange(event.target.value)} placeholder={storyHint} />
        </FormField>
      </div>
    );
  }

  function equipmentTagRow(
    field: "accessories" | "symbols",
    icon: string,
    label: string,
    values: string[],
    onChange: (values: string[]) => void,
  ) {
    if (locked("clothing", field)) return lockedRow(label, values.filter(Boolean).join(", "));
    const hasValues = values.some((v) => v.trim());
    const isOpen = expandedEquipment.has(field);
    if (!isOpen && !hasValues) {
      return (
        <div className="wardrobe-equipment-row" key={field}>
          <span className="wardrobe-equipment-icon" aria-hidden="true">
            {icon}
          </span>
          <span className="wardrobe-equipment-label">{label}</span>
          <Button variant="ghost" onClick={() => toggleEquipment(field)}>
            + Add
          </Button>
        </div>
      );
    }
    if (!isOpen && hasValues) {
      return (
        <div className="wardrobe-equipment-row" key={field}>
          <span className="wardrobe-equipment-icon" aria-hidden="true">
            {icon}
          </span>
          <span className="wardrobe-equipment-label">{label}</span>
          <span className="wardrobe-equipment-value">{values.filter(Boolean).join(", ")}</span>
          <Button variant="ghost" onClick={() => toggleEquipment(field)}>
            Edit
          </Button>
        </div>
      );
    }
    return (
      <div className="wardrobe-equipment-row wardrobe-equipment-row-open" key={field}>
        <FormField
          label={`${icon} ${label}`}
          action={
            <Button variant="ghost" onClick={() => toggleEquipment(field)}>
              Done
            </Button>
          }
        >
          <TagChipList values={values} onChange={onChange} />
        </FormField>
      </div>
    );
  }

  function summaryCard(
    key: SectionKey,
    title: string,
    description: string,
    lines: string[],
    editor: ReactNode,
  ) {
    if (editingSection === key) {
      return (
        <Card
          title={title}
          description={description}
          action={
            <Button variant="ghost" onClick={() => setEditingSection(null)}>
              Done
            </Button>
          }
        >
          {editor}
        </Card>
      );
    }
    return (
      <Card
        title={title}
        description={description}
        action={
          <Button variant="secondary" onClick={() => setEditingSection(key)}>
            ✏ Edit
          </Button>
        }
      >
        {lines.length > 0 ? (
          <ul className="dna-summary-list">
            {lines.map((line, index) => (
              <li key={`${key}-${index}`}>{line}</li>
            ))}
          </ul>
        ) : (
          <p className="dna-summary-empty">Nothing authored yet.</p>
        )}
      </Card>
    );
  }

  const identityEditor = (
    <>
      <div className="dna-field-grid">
        {textField("identity", "canonical_name", "Canonical Name", fields.identity.canonical_name, (v) =>
          patchSection("identity", { canonical_name: v }),
        )}
        {textField("identity", "alias", "Alias", fields.identity.alias, (v) => patchSection("identity", { alias: v }))}
        {textField("identity", "hero_title", "Hero Title", fields.identity.hero_title, (v) =>
          patchSection("identity", { hero_title: v }),
        )}
        {textField("identity", "role", "Role", fields.identity.role, (v) => patchSection("identity", { role: v }))}
        {textField(
          "identity",
          "mathematical_domain",
          "Mathematical Domain",
          fields.identity.mathematical_domain,
          (v) => patchSection("identity", { mathematical_domain: v }),
        )}
        {textField("identity", "galaxy", "Galaxy", fields.identity.galaxy, (v) => patchSection("identity", { galaxy: v }))}
        {textField("identity", "constellation", "Constellation", fields.identity.constellation, (v) =>
          patchSection("identity", { constellation: v }),
        )}
        {textField(
          "identity",
          "mathematical_symbol",
          "Mathematical Symbol",
          fields.identity.mathematical_symbol,
          (v) => patchSection("identity", { mathematical_symbol: v }),
        )}
        {textField("identity", "archetype", "Archetype", fields.identity.archetype, (v) =>
          patchSection("identity", { archetype: v }),
        )}
      </div>
      {textField("identity", "core_mission", "Core Mission", fields.identity.core_mission, (v) =>
        patchSection("identity", { core_mission: v }),
        { multiline: true },
      )}
    </>
  );

  const biologicalEditor = (
    <>
      <div className="dna-field-grid">
        {chipField(
          "biological_visual",
          "species",
          "Species",
          fields.biological_visual.species,
          (v) => patchSection("biological_visual", { species: v }),
          vocabulary.species,
        )}
        {chipField(
          "biological_visual",
          "gender",
          "Gender",
          fields.biological_visual.gender,
          (v) => patchSection("biological_visual", { gender: v }),
          vocabulary.gender,
        )}
        {chipField(
          "biological_visual",
          "ethnicity",
          "Ethnicity",
          fields.biological_visual.ethnicity,
          (v) => patchSection("biological_visual", { ethnicity: v }),
          vocabulary.ethnicity,
        )}
        {chipField(
          "biological_visual",
          "age_category",
          "Age Category",
          fields.biological_visual.age_category,
          (v) => patchSection("biological_visual", { age_category: v }),
          vocabulary.age_category,
        )}
        {textField(
          "biological_visual",
          "approximate_age",
          "Approximate Age",
          fields.biological_visual.approximate_age,
          (v) => patchSection("biological_visual", { approximate_age: v }),
        )}
        {textField("biological_visual", "height", "Height", fields.biological_visual.height, (v) =>
          patchSection("biological_visual", { height: v }),
        )}
        {chipField(
          "biological_visual",
          "body_build",
          "Body Build",
          fields.biological_visual.body_build,
          (v) => patchSection("biological_visual", { body_build: v }),
          vocabulary.body_build,
        )}
        {chipField(
          "biological_visual",
          "skin_tone",
          "Skin Tone",
          fields.biological_visual.skin_tone,
          (v) => patchSection("biological_visual", { skin_tone: v }),
          vocabulary.skin_tone,
        )}
        {chipField(
          "biological_visual",
          "hair_color",
          "Hair Color",
          fields.biological_visual.hair_color,
          (v) => patchSection("biological_visual", { hair_color: v }),
          vocabulary.hair_color,
        )}
        {chipField(
          "biological_visual",
          "hair_style",
          "Hair Style",
          fields.biological_visual.hair_style,
          (v) => patchSection("biological_visual", { hair_style: v }),
          vocabulary.hair_style,
        )}
        {chipField(
          "biological_visual",
          "eye_color",
          "Eye Color",
          fields.biological_visual.eye_color,
          (v) => patchSection("biological_visual", { eye_color: v }),
          vocabulary.eye_color,
        )}
        {textField(
          "biological_visual",
          "facial_hair",
          "Facial Hair",
          fields.biological_visual.facial_hair,
          (v) => patchSection("biological_visual", { facial_hair: v }),
        )}
      </div>
      {tagField(
        "biological_visual",
        "distinctive_features",
        "Distinctive Features",
        fields.biological_visual.distinctive_features,
        (v) => patchSection("biological_visual", { distinctive_features: v }),
      )}
    </>
  );

  const clothingEditor = (
    // v3.6.0 -- "Hero Wardrobe". "Let's dress your hero," not "please
    // fill in the database": a vertical archetype picker instead of a
    // chip row, Cape/Hat/Footwear/Accessories/Symbols collapsed to
    // "+ Add" until opted into, click-to-toggle color swatches, a
    // featured Artifact card with a 12-archetype starter library, and
    // a live SVG preview (`WardrobePreview`) reading these same
    // fields on every keystroke -- the "biggest missing piece" from
    // the feedback that scoped this release. Jewelry/Weapons move
    // behind one more "Show More" -- most heroes need neither.
    <div className="wardrobe-editor-layout">
      <div className="wardrobe-editor-fields">
        <FormField label="👕 Signature Outfit">
          {locked("clothing", "signature_outfit") ? (
            lockedRow("Signature Outfit", fields.clothing.signature_outfit)
          ) : (
            <WardrobeArchetypePicker
              options={vocabulary.clothing_archetype}
              value={fields.clothing.signature_outfit}
              onChange={(v) => patchSection("clothing", { signature_outfit: v })}
            />
          )}
        </FormField>

        <div className="wardrobe-section">
          <p className="wardrobe-section-heading">🎒 Equipment</p>
          {equipmentRow(
            "cape",
            "🧣",
            "Cape",
            fields.clothing.cape,
            (v) => patchSection("clothing", { cape: v }),
            'Why does the hero wear it? e.g. "Vector\'s cloak contains the star maps of every mathematical galaxy."',
          )}
          {equipmentRow(
            "hat",
            "🎩",
            "Hat",
            fields.clothing.hat,
            (v) => patchSection("clothing", { hat: v }),
            "What does it mean to them, not just what it looks like?",
          )}
          {equipmentRow("footwear", "👢", "Footwear", fields.clothing.footwear, (v) =>
            patchSection("clothing", { footwear: v }),
          )}
          {equipmentTagRow("accessories", "💍", "Accessories", fields.clothing.accessories, (v) =>
            patchSection("clothing", { accessories: v }),
          )}
          {equipmentTagRow("symbols", "🔣", "Symbols", fields.clothing.symbols, (v) =>
            patchSection("clothing", { symbols: v }),
          )}
        </div>

        <div className="wardrobe-section">
          <p className="wardrobe-section-heading">🎨 Colors</p>
          <FormField label="Primary Colors">
            {locked("clothing", "primary_colors") ? (
              lockedRow("Primary Colors", fields.clothing.primary_colors.filter(Boolean).join(", "))
            ) : (
              <ColorSwatchPicker
                palette={WARDROBE_COLOR_PALETTE}
                values={fields.clothing.primary_colors}
                onChange={(v) => patchSection("clothing", { primary_colors: v })}
              />
            )}
          </FormField>
          <FormField label="Secondary Colors">
            {locked("clothing", "secondary_colors") ? (
              lockedRow("Secondary Colors", fields.clothing.secondary_colors.filter(Boolean).join(", "))
            ) : (
              <ColorSwatchPicker
                palette={WARDROBE_COLOR_PALETTE}
                values={fields.clothing.secondary_colors}
                onChange={(v) => patchSection("clothing", { secondary_colors: v })}
              />
            )}
          </FormField>
        </div>

        <Card
          title="⭐ Signature Mathematical Artifact"
          description="Almost as important as the character -- the object that makes this hero instantly recognizable."
          emphasis="featured"
        >
          <div className="wardrobe-artifact-library">
            {ARTIFACT_LIBRARY.map((artifact) => (
              <button
                key={artifact.key}
                type="button"
                className="wardrobe-artifact-chip"
                onClick={() =>
                  patchSection("clothing", {
                    mathematical_artifact: fields.clothing.mathematical_artifact.trim()
                      ? fields.clothing.mathematical_artifact
                      : artifact.starter,
                  })
                }
              >
                <span aria-hidden="true">{artifact.icon}</span> {artifact.label}
              </button>
            ))}
          </div>
          {locked("clothing", "mathematical_artifact") ? (
            lockedRow("Mathematical Artifact", fields.clothing.mathematical_artifact)
          ) : (
            <FormField label="Name it. What does it look like? What power does it hold? Where did it come from?">
              <TextArea
                value={fields.clothing.mathematical_artifact}
                onChange={(event) => patchSection("clothing", { mathematical_artifact: event.target.value })}
                rows={5}
              />
            </FormField>
          )}
        </Card>

        <div className="wardrobe-advanced">
          <button
            type="button"
            className="wardrobe-advanced-toggle"
            onClick={() => setAdvancedOpen((open) => !open)}
          >
            {advancedOpen ? "▲ Hide Advanced Details" : "▼ Show More (Jewelry, Weapons)"}
          </button>
          {advancedOpen && (
            <>
              {tagField("clothing", "jewelry", "Jewelry", fields.clothing.jewelry, (v) =>
                patchSection("clothing", { jewelry: v }),
              )}
              {tagField("clothing", "weapons", "Weapons", fields.clothing.weapons, (v) =>
                patchSection("clothing", { weapons: v }),
              )}
            </>
          )}
        </div>
      </div>

      <div className="wardrobe-editor-preview">
        <WardrobePreview
          archetype={fields.clothing.signature_outfit}
          primaryColors={fields.clothing.primary_colors}
          secondaryColors={fields.clothing.secondary_colors}
          cape={fields.clothing.cape}
          hat={fields.clothing.hat}
          footwear={fields.clothing.footwear}
          accessories={fields.clothing.accessories}
          mathematicalArtifact={fields.clothing.mathematical_artifact}
          accentColor={characterAccent}
        />
      </div>
    </div>
  );

  const personalityEditor = (
    <>
      {textField("personality", "core_personality", "Core Personality", fields.personality.core_personality, (v) =>
        patchSection("personality", { core_personality: v }),
        { multiline: true },
      )}
      <div className="dna-field-grid">
        {chipField(
          "personality",
          "leadership_style",
          "Leadership Style",
          fields.personality.leadership_style,
          (v) => patchSection("personality", { leadership_style: v }),
          vocabulary.leadership_style,
        )}
        {chipField(
          "personality",
          "speech_style",
          "Speech Style",
          fields.personality.speech_style,
          (v) => patchSection("personality", { speech_style: v }),
          vocabulary.speech_style,
        )}
        {textField(
          "personality",
          "emotional_tone",
          "Emotional Tone",
          fields.personality.emotional_tone,
          (v) => patchSection("personality", { emotional_tone: v }),
        )}
      </div>
      {sliderField(
        "personality",
        "humor",
        "Humor",
        fields.personality.humor,
        (v) => patchSection("personality", { humor: v }),
        vocabulary.humor_level,
      )}
      {textField("personality", "motivation", "Motivation", fields.personality.motivation, (v) =>
        patchSection("personality", { motivation: v }),
        { multiline: true },
      )}
      {textField("personality", "fear", "Fear", fields.personality.fear, (v) =>
        patchSection("personality", { fear: v }),
        { multiline: true },
      )}
      {textField("personality", "greatest_goal", "Greatest Goal", fields.personality.greatest_goal, (v) =>
        patchSection("personality", { greatest_goal: v }),
        { multiline: true },
      )}
      {tagField("personality", "strengths", "Strengths", fields.personality.strengths, (v) =>
        patchSection("personality", { strengths: v }),
      )}
      {tagField("personality", "weaknesses", "Weaknesses", fields.personality.weaknesses, (v) =>
        patchSection("personality", { weaknesses: v }),
      )}
    </>
  );

  const checklist = sectionChecklist(dna);

  const renderWizard = () => {
    const step = WIZARD_STEPS[wizardStep];
    const isReview = step.key === "review";
    return (
      <Card
        title="Guided Setup"
        description={`Step ${wizardStep + 1} of ${WIZARD_STEPS.length} — ${step.title}`}
        action={
          <Button variant="ghost" onClick={() => setGuided(false)}>
            Skip to full editor
          </Button>
        }
      >
        <div className="dna-wizard-dots">
          {WIZARD_STEPS.map((s, index) => (
            <span
              key={s.key}
              className={`dna-wizard-dot${index === wizardStep ? " dna-wizard-dot-active" : ""}${
                index < wizardStep ? " dna-wizard-dot-done" : ""
              }`}
            />
          ))}
        </div>
        <h4 className="dna-wizard-heading">{step.subtitle}</h4>

        {step.key === "identity" && (
          <>
            {identityEditor}
            <div className="dna-wizard-suggest">
              <Button variant="secondary" onClick={handleGenerateSuggestions}>
                ✨ Generate Suggested DNA
              </Button>
              <p className="dna-wizard-suggest-hint">
                Fills Galaxy, Constellation, Mathematical Symbol, and Core Mission above, plus
                biology, clothing, and personality defaults -- never overwrites anything already
                filled in.
              </p>
            </div>
          </>
        )}
        {step.key === "biological_visual" && biologicalEditor}
        {step.key === "clothing" && clothingEditor}
        {step.key === "personality" && personalityEditor}
        {isReview && (
          <div className="dna-wizard-review">
            {summaryCard("identity", "Canon Identity", "", summarizeIdentity(fields), identityEditor)}
            {summaryCard(
              "biological_visual",
              "Biological & Visual Identity",
              "",
              summarizeBiological(fields),
              biologicalEditor,
            )}
            {summaryCard("clothing", "Hero Wardrobe", "", summarizeClothing(fields), clothingEditor)}
            {summaryCard("personality", "Personality DNA", "", summarizePersonality(fields), personalityEditor)}
          </div>
        )}

        <div className="dna-wizard-nav">
          <Button variant="ghost" onClick={() => setWizardStep((s) => Math.max(0, s - 1))} disabled={wizardStep === 0}>
            Back
          </Button>
          {isReview ? (
            <Button requires="canon.write" onClick={() => void handleSaveDraft()} disabled={saving}>
              {saving ? "Saving…" : "Save Draft"}
            </Button>
          ) : (
            <Button onClick={() => setWizardStep((s) => Math.min(WIZARD_STEPS.length - 1, s + 1))}>Next</Button>
          )}
        </div>
      </Card>
    );
  };

  return (
    <div className="dna-panel">
      <Card
        title="Character DNA"
        description={dna.id}
        action={
          <div className="dna-header-actions">
            <Button variant="ghost" onClick={() => { setGuided((g) => !g); setWizardStep(0); }}>
              {guided ? "Exit Guided Setup" : "Guided Setup"}
            </Button>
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

      <Card title="Character DNA Checklist" description={`Generation readiness: ${dna.readiness.generation_ready_pct}%`}>
        <div className="dna-checklist-row">
          <ProgressRing value={dna.readiness.generation_ready_pct / 100} size={56}>
            <span className="dna-checklist-ring-label">{dna.readiness.generation_ready_pct}%</span>
          </ProgressRing>
          <ul className="dna-checklist-list">
            {checklist.map((item) => (
              <li key={item.label}>
                <Badge tone={checklistTone(item.state)}>
                  {item.state === "ready" ? "✓" : item.state === "in-progress" ? "○" : "—"}
                </Badge>
                <span>{item.label}</span>
                <span className="dna-checklist-state">{checklistLabel(item.state)}</span>
              </li>
            ))}
          </ul>
        </div>
        <Button variant="ghost" onClick={() => setDetailOpen((open) => !open)}>
          {detailOpen ? "Hide details" : "Show details"}
        </Button>
        {detailOpen && (
          <div className="dna-checklist-detail">
            <div className="dna-readiness-grid">
              <div className="dna-readiness-row">
                <span>Voice Defaults</span>
                <span>{dna.readiness.voice_defaults_status}</span>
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
            {rawOpen && <pre className="dna-raw-json">{JSON.stringify(dna.raw_data, null, 2)}</pre>}
          </div>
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
            <Button requires="canon.write"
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
            <Button requires="canon.write" onClick={() => void handleCreateRevision()} disabled={revisioning}>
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

      {guided ? (
        renderWizard()
      ) : (
        <>
          {summaryCard("identity", "Canon Identity", "Who this hero is, canonically.", summarizeIdentity(fields), identityEditor)}
          {summaryCard(
            "biological_visual",
            "Biological & Visual Identity",
            "Species, demographics, and physical appearance.",
            summarizeBiological(fields),
            biologicalEditor,
          )}
          {summaryCard("clothing", "Hero Wardrobe", "Outfit, equipment, and signature artifact.", summarizeClothing(fields), clothingEditor)}
          {summaryCard(
            "personality",
            "Personality DNA",
            "Voice, motivation, and emotional character.",
            summarizePersonality(fields),
            personalityEditor,
          )}

          <div className="dna-save-bar">
            <Button requires="canon.write" onClick={() => void handleSaveDraft()} disabled={saving || !dirty}>
              {saving ? "Saving…" : "Save Draft"}
            </Button>
            {saveSuccess && !dirty && <span className="dna-save-success">Saved.</span>}
          </div>
        </>
      )}
    </div>
  );
}
