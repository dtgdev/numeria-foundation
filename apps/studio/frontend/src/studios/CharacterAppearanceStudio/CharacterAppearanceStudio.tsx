import { useEffect, useState } from "react";

import "./CharacterAppearanceStudio.css";

import {
  approveCharacterAppearance,
  createAppearanceRevision,
  createCharacterAppearance,
  getAppearanceHistory,
  getCharacterAppearance,
  getCharacterAppearanceVocabulary,
  listCharacterAppearances,
  listCharacters,
  updateCharacterAppearance,
  validateAppearanceApproval,
  type ApprovalDiagnostic,
  type CharacterAppearanceDetail,
  type CharacterAppearanceGovernedFields,
  type CharacterAppearanceRevisionSummary,
  type CharacterAppearanceSummary,
  type CharacterAppearanceVocabulary,
  type CharacterOption,
  type DiversityAttributesFields,
} from "../../api/characterAppearance";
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
import { CharacterReferenceSetSection } from "./CharacterReferenceSetSection";
import { useStudio } from "../../hooks";

//  Mirrors `numeria_forge.appearance.vocabulary`'s closed vocabulary
//  exactly -- single source of truth lives there. Only `height` has a
//  closed vocabulary in v1.2.0 (see that module's own docstring for
//  why the other fields stay open freeform text).
const HEIGHT_CATEGORIES = ["child", "teen", "young-adult", "adult", "elder"];

function emptyDiversityFields(): DiversityAttributesFields {
  return {
    hair_texture: "",
    body_type: "",
    disability_traits: [],
    cultural_signifiers: [],
    eye_shape: "",
    age_range: "",
    hair_style: "",
    hair_length: "",
    nose_profile: "",
    lips: "",
    jaw_shape: "",
    cheekbones: "",
    freckles: "",
    facial_hair: "",
  };
}

function emptyFields(defaultCharacterId = ""): CharacterAppearanceGovernedFields {
  return {
    name: "",
    character_id: defaultCharacterId,
    hair: "",
    eyes: "",
    face_shape: "",
    build: "",
    height: "",
    skin_tone: "",
    smile: "",
    expression_range: [],
    accessories: [],
    forbidden: [],
    description: null,
    diversity_attributes: emptyDiversityFields(),
  };
}

function fieldsFromDetail(detail: CharacterAppearanceDetail): CharacterAppearanceGovernedFields {
  return {
    ...detail.fields,
    expression_range: [...detail.fields.expression_range],
    accessories: [...detail.fields.accessories],
    forbidden: [...detail.fields.forbidden],
    diversity_attributes: {
      ...detail.fields.diversity_attributes,
      disability_traits: [...detail.fields.diversity_attributes.disability_traits],
      cultural_signifiers: [...detail.fields.diversity_attributes.cultural_signifiers],
    },
  };
}

function listToText(items: string[]): string {
  return items.join(", ");
}

function textToList(text: string): string[] {
  return text
    .split(",")
    .map((entry) => entry.trim())
    .filter(Boolean);
}

function usageStatusTone(item: { approval_status: string; published: boolean }): BadgeTone {
  if (item.published) return "success";
  if (item.approval_status === "approved") return "success";
  if (item.approval_status === "rejected") return "danger";
  return "neutral";
}

/** v1.2.0 -- "Character Appearance Bible". Browse, author, and
 * preview `CharacterAppearance` Canon records -- what a Character
 * actually looks like (hair/eyes/face/build/height/skin
 * tone/smile/expression range/signature accessories/forbidden
 * traits), Canon, not a prompt fragment. Feeds
 * `build_portrait_prompt()` alongside (not instead of) a resolved
 * Style Bible: this Studio only ever writes the `CharacterAppearance`
 * record itself; generating a real illustration from it stays on
 * Artwork Studio / `ArtworkAuthoringPanel`, unchanged. Built directly
 * on the shared `components/bible/` layout (Bible / Metadata /
 * Governed Fields / Resolved Specification / Diagnostics / Usage),
 * the same pattern Artwork Style Studio was rebuilt onto in this same
 * release, per the product feedback that every governed-Canon "Bible"
 * Studio should "eventually look identical." */
export function CharacterAppearanceStudio() {
  //  v1.8.0 -- "Character Appearance Approval & Publishing Workflow"
  //  (Diagnostics section). Artwork Studio's "Open Appearance Bible"
  //  action calls the shared `selectEntity()` + `setActiveSection()`
  //  the same way every other cross-Studio "open this record" jump in
  //  this codebase already does (see `StudioApplication`'s own
  //  `onOpenEntity`) -- this Studio just has to notice when the
  //  shared selection is a CharacterAppearance and adopt it, exactly
  //  like `CharacterStudio` already does for `selectedEntity`.
  const { selectedEntity } = useStudio();

  const [appearances, setAppearances] = useState<CharacterAppearanceSummary[] | null>(null);
  const [listError, setListError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const [characters, setCharacters] = useState<CharacterOption[]>([]);
  const [vocabulary, setVocabulary] = useState<CharacterAppearanceVocabulary | null>(null);

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<CharacterAppearanceDetail | null>(null);
  const [detailError, setDetailError] = useState<string | null>(null);

  const [draft, setDraft] = useState<CharacterAppearanceGovernedFields | null>(null);
  const [creating, setCreating] = useState(false);
  const [saving, setSaving] = useState(false);
  const [approving, setApproving] = useState(false);
  const [revising, setRevising] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [actionNote, setActionNote] = useState<string | null>(null);

  //  v1.8.0 -- "Character Appearance Approval & Publishing Workflow".
  const [approverName, setApproverName] = useState("");
  const [changeSummary, setChangeSummary] = useState("");
  const [approvalDiagnostics, setApprovalDiagnostics] = useState<ApprovalDiagnostic[]>([]);
  const [history, setHistory] = useState<CharacterAppearanceRevisionSummary[]>([]);

  //  v1.8.1 -- "Approve & Publish / Replace Default" (AC-12). Only
  //  read when `detail.existing_default` is non-null -- otherwise
  //  Approve always makes this the default automatically (AC-11),
  //  no prompt shown at all. Defaults to "Yes, replace" since that's
  //  almost always what an author revising a Character's look wants.
  const [makeDefaultChoice, setMakeDefaultChoice] = useState(true);

  function refreshList(selectAfter?: string) {
    setLoading(true);
    setListError(null);
    listCharacterAppearances()
      .then((response) => {
        setAppearances(response);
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

  //  v1.8.0 -- adopt the shared Studio selection whenever it names a
  //  CharacterAppearance -- the other half of the "Open Appearance
  //  Bible" jump described above.
  useEffect(() => {
    if (selectedEntity?.type === "CharacterAppearance") {
      setCreating(false);
      setSelectedId(selectedEntity.id);
    }
  }, [selectedEntity]);

  useEffect(() => {
    listCharacters()
      .then(setCharacters)
      .catch(() => setCharacters([]));
  }, []);

  useEffect(() => {
    getCharacterAppearanceVocabulary()
      .then(setVocabulary)
      .catch(() => setVocabulary(null));
  }, []);

  useEffect(() => {
    if (!selectedId || creating) {
      return;
    }
    let cancelled = false;
    setDetailError(null);
    setActionError(null);
    setActionNote(null);
    setApprovalDiagnostics([]);
    setHistory([]);
    setChangeSummary("");
    setMakeDefaultChoice(true);
    getCharacterAppearance(selectedId)
      .then((response) => {
        if (cancelled) return;
        setDetail(response);
        setDraft(fieldsFromDetail(response));

        //  v1.8.0 -- fetch approval-blocking diagnostics for a Draft
        //  (AC-3/AC-9: show them before the user even attempts to
        //  approve) and this record's revision history (AC-8).
        if (response.status === "DRAFT") {
          validateAppearanceApproval(response.id)
            .then((diagnostics) => {
              if (!cancelled) setApprovalDiagnostics(diagnostics);
            })
            .catch(() => {
              if (!cancelled) setApprovalDiagnostics([]);
            });
        }
        getAppearanceHistory(response.id)
          .then((entries) => {
            if (!cancelled) setHistory(entries);
          })
          .catch(() => {
            if (!cancelled) setHistory([]);
          });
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
    setDraft(emptyFields(characters[0]?.id ?? ""));
    setActionError(null);
    setActionNote(null);
  }

  function cancelCreate() {
    setCreating(false);
    setDraft(detail ? fieldsFromDetail(detail) : null);
  }

  function updateDraft<K extends keyof CharacterAppearanceGovernedFields>(
    key: K,
    value: CharacterAppearanceGovernedFields[K],
  ) {
    setDraft((current) => (current ? { ...current, [key]: value } : current));
  }

  function updateDiversityDraft<K extends keyof DiversityAttributesFields>(
    key: K,
    value: DiversityAttributesFields[K],
  ) {
    setDraft((current) =>
      current
        ? {
            ...current,
            diversity_attributes: { ...current.diversity_attributes, [key]: value },
          }
        : current,
    );
  }

  async function handleSave() {
    if (!draft) return;
    setSaving(true);
    setActionError(null);
    setActionNote(null);
    try {
      if (creating) {
        const created = await createCharacterAppearance(draft);
        setCreating(false);
        refreshList(created.id);
        setActionNote(`Created ${created.id} as a draft.`);
      } else if (selectedId) {
        const updated = await updateCharacterAppearance(selectedId, draft);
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

  //  v1.8.0/v1.8.1 -- "Character Appearance Approval & Publishing
  //  Workflow" (AC-2/AC-5, AC-11, AC-12). The only way a Draft
  //  becomes CANON -- validates server-side first, so a stale
  //  client-side `approvalDiagnostics` snapshot can never let an
  //  invalid approval through. When `detail.existing_default` is
  //  set, the user's explicit Yes/No answer (`makeDefaultChoice`) is
  //  sent through as the override; otherwise `undefined` lets the
  //  backend decide automatically (AC-11: first CANON appearance for
  //  a Character always becomes its default, no prompt needed).
  async function handleApprove() {
    if (!selectedId) return;
    setApproving(true);
    setActionError(null);
    setActionNote(null);
    try {
      const updated = await approveCharacterAppearance(
        selectedId,
        approverName.trim() || "Studio User",
        changeSummary.trim() || undefined,
        detail?.existing_default ? makeDefaultChoice : undefined,
      );
      setDetail(updated);
      setDraft(fieldsFromDetail(updated));
      setApprovalDiagnostics([]);
      refreshList(selectedId);
      getAppearanceHistory(selectedId)
        .then(setHistory)
        .catch(() => undefined);
      setActionNote(
        updated.is_default
          ? "Approved and published -- status is now CANON and this is the Character's default appearance."
          : "Approved -- status is now CANON as an alternate appearance (not the Character's default).",
      );
    } catch (error) {
      setActionError((error as Error).message);
    } finally {
      setApproving(false);
    }
  }

  //  v1.8.0 (AC-6). The only way to edit an already-CANON Appearance
  //  Bible -- creates a new DRAFT revision and switches to it.
  async function handleCreateRevision() {
    if (!selectedId) return;
    setRevising(true);
    setActionError(null);
    setActionNote(null);
    try {
      const revision = await createAppearanceRevision(selectedId);
      refreshList(revision.id);
      setActionNote(
        `Created revision ${revision.id} as a new Draft -- edit and Approve it to supersede the current Canon.`,
      );
    } catch (error) {
      setActionError((error as Error).message);
    } finally {
      setRevising(false);
    }
  }

  const railItems: BibleListItem[] = (appearances ?? []).map((appearance) => ({
    id: appearance.id,
    name: appearance.name,
    status: appearance.status,
    isDefault: appearance.is_default,
    subtitle: appearance.character_name,
  }));

  const resolvedFields: BibleResolvedField[] | null = detail?.resolved
    ? [
        { label: "Hair", value: detail.resolved.hair },
        { label: "Eyes", value: detail.resolved.eyes },
        { label: "Face Shape", value: detail.resolved.face_shape },
        { label: "Build", value: detail.resolved.build },
        { label: "Height", value: detail.resolved.height },
        { label: "Skin Tone", value: detail.resolved.skin_tone },
        { label: "Smile", value: detail.resolved.smile },
        { label: "Expression Range", value: detail.resolved.expression_range.join(", ") },
        ...(detail.resolved.accessories.length > 0
          ? [{ label: "Accessories", value: detail.resolved.accessories.join(", ") }]
          : []),
        ...(detail.resolved.forbidden.length > 0
          ? [{ label: "Forbidden", value: detail.resolved.forbidden.join(", ") }]
          : []),
        ...(detail.resolved.diversity?.hair_texture
          ? [{ label: "Hair Texture", value: detail.resolved.diversity.hair_texture }]
          : []),
        ...(detail.resolved.diversity?.hair_style
          ? [{ label: "Hair Style", value: detail.resolved.diversity.hair_style }]
          : []),
        ...(detail.resolved.diversity?.hair_length
          ? [{ label: "Hair Length", value: detail.resolved.diversity.hair_length }]
          : []),
        ...(detail.resolved.diversity?.eye_shape
          ? [{ label: "Eye Shape", value: detail.resolved.diversity.eye_shape }]
          : []),
        ...(detail.resolved.diversity?.body_type
          ? [{ label: "Body Type", value: detail.resolved.diversity.body_type }]
          : []),
        ...(detail.resolved.diversity?.age_range
          ? [{ label: "Age Range", value: detail.resolved.diversity.age_range }]
          : []),
        ...(detail.resolved.diversity?.nose_profile
          ? [{ label: "Nose Profile", value: detail.resolved.diversity.nose_profile }]
          : []),
        ...(detail.resolved.diversity?.lips
          ? [{ label: "Lips", value: detail.resolved.diversity.lips }]
          : []),
        ...(detail.resolved.diversity?.jaw_shape
          ? [{ label: "Jaw Shape", value: detail.resolved.diversity.jaw_shape }]
          : []),
        ...(detail.resolved.diversity?.cheekbones
          ? [{ label: "Cheekbones", value: detail.resolved.diversity.cheekbones }]
          : []),
        ...(detail.resolved.diversity?.freckles
          ? [{ label: "Freckles", value: detail.resolved.diversity.freckles }]
          : []),
        ...(detail.resolved.diversity?.facial_hair
          ? [{ label: "Facial Hair", value: detail.resolved.diversity.facial_hair }]
          : []),
        ...(detail.resolved.diversity?.disability_traits.length
          ? [
              {
                label: "Disability Representation",
                value: detail.resolved.diversity.disability_traits.join(", "),
              },
            ]
          : []),
        ...(detail.resolved.diversity?.cultural_signifiers.length
          ? [
              {
                label: "Cultural Signifiers",
                value: detail.resolved.diversity.cultural_signifiers.join(", "),
              },
            ]
          : []),
      ]
    : null;

  const usageItems: BibleUsageItem[] = (detail?.usage ?? []).map((item) => ({
    id: item.take_id,
    label: item.label,
    status: item.published ? "Published" : item.approval_status || "pending",
    statusTone: usageStatusTone(item),
  }));

  return (
    <div className="character-appearance-studio">
      <BibleRail
        title="Character Appearance"
        description="What a Character actually looks like -- governed Canon, not a prompt fragment. Feeds build_portrait_prompt() alongside the Foundation's Style Bible. No image generation lives here."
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

      <section className="character-appearance-detail">
        {detailError && <StatusMessage tone="danger">{detailError}</StatusMessage>}

        {!creating && !detail && !detailError && (
          <p className="character-appearance-status">
            Select an Appearance Bible, or create a new one.
          </p>
        )}

        {draft && (creating || detail) && (
          <>
            <header className="character-appearance-detail-header">
              <h2>{creating ? "New Appearance Bible" : detail?.fields.name}</h2>
              <div className="character-appearance-detail-actions">
                {creating && (
                  <Button variant="ghost" onClick={cancelCreate}>
                    Cancel
                  </Button>
                )}
                {/*  v1.8.0 -- "Character Appearance Approval & Publishing
                 *  Workflow" (AC-9). Draft state: Save + Approve
                 *  available, Publish shown disabled (Approve already
                 *  publishes in this single-stage workflow -- kept
                 *  visible, not removed, for forward compatibility with
                 *  a future multi-stage review). Canon state: "Save
                 *  Changes" shown disabled (a published record is never
                 *  edited in place) + "Create Revision" available. */}
                {(creating || detail?.status !== "CANON") && (
                  <Button requires="canon.write"
                    onClick={handleSave}
                    disabled={saving || !draft.name || !draft.character_id}
                  >
                    {saving ? "Saving..." : creating ? "Create Draft" : "Save"}
                  </Button>
                )}
                {!creating && detail?.status === "CANON" && (
                  <Button
                    disabled
                    title="This Appearance Bible is published Canon -- editing it directly isn't allowed. Use Create Revision instead."
                  >
                    Save Changes
                  </Button>
                )}
                {/*  v1.8.1 -- "Approve & Publish / Replace Default" (AC-11/
                 *  AC-12). The old disabled ghost "Publish" button is
                 *  gone -- there was never a separate Publish step, and
                 *  it only added a dead-end control with no way to
                 *  reach CANON/Default from it. A single Approve
                 *  action now reads "Approve & Publish" when this will
                 *  be the Character's first CANON appearance (AC-11:
                 *  automatic default, no prompt needed), or plain
                 *  "Approve" alongside the explicit replace-default
                 *  prompt below when the Character already has one
                 *  (AC-12). */}
                {!creating && detail?.status === "DRAFT" && (
                  <Button requires="canon.write"
                    variant="secondary"
                    onClick={handleApprove}
                    disabled={approving || approvalDiagnostics.length > 0}
                    title={
                      approvalDiagnostics.length > 0
                        ? "Resolve the diagnostics below before this Appearance Bible can be approved."
                        : undefined
                    }
                  >
                    {approving
                      ? "Approving..."
                      : detail?.existing_default
                        ? "Approve"
                        : "Approve & Publish"}
                  </Button>
                )}
                {!creating && detail?.status === "CANON" && (
                  <Button requires="canon.write" variant="secondary" onClick={handleCreateRevision} disabled={revising}>
                    {revising ? "Creating Revision..." : "Create Revision"}
                  </Button>
                )}
              </div>
            </header>

            {!creating && detail?.status === "DRAFT" && (
              <div className="character-appearance-approval-panel">
                <div className="character-appearance-form-grid">
                  <FormField label="Approved By" htmlFor="appearance-approver">
                    <TextInput
                      id="appearance-approver"
                      value={approverName}
                      onChange={(event) => setApproverName(event.target.value)}
                      placeholder="Studio User"
                    />
                  </FormField>
                  <FormField
                    label="Change Summary"
                    htmlFor="appearance-change-summary"
                    description="Optional -- shown in this Appearance Bible's version history."
                  >
                    <TextInput
                      id="appearance-change-summary"
                      value={changeSummary}
                      onChange={(event) => setChangeSummary(event.target.value)}
                    />
                  </FormField>
                </div>
                {approvalDiagnostics.length > 0 && (
                  <StatusMessage tone="danger">
                    <strong>Character Appearance is Draft.</strong> Approve is blocked until
                    these are resolved:
                    <ul className="bible-diagnostics-list">
                      {approvalDiagnostics.map((diagnostic, index) => (
                        <li key={index}>{diagnostic.message}</li>
                      ))}
                    </ul>
                  </StatusMessage>
                )}
                {/*  v1.8.1 -- "Approve & Publish / Replace Default"
                 *  (AC-12). Only rendered when the Character already
                 *  has a different CANON default -- otherwise AC-11's
                 *  automatic-default rule applies with no decision
                 *  needed. Pre-selected to "Yes" (the common case:
                 *  authoring a revised look for a Character). */}
                {detail?.existing_default && (
                  <div className="character-appearance-default-prompt">
                    <p className="character-appearance-default-prompt-question">
                      Make this the default appearance for{" "}
                      <strong>{detail.existing_default.name}</strong>?
                    </p>
                    <label className="character-appearance-default-prompt-option">
                      <input
                        type="radio"
                        name="appearance-make-default"
                        checked={makeDefaultChoice}
                        onChange={() => setMakeDefaultChoice(true)}
                      />
                      Yes (replaces the current default)
                    </label>
                    <label className="character-appearance-default-prompt-option">
                      <input
                        type="radio"
                        name="appearance-make-default"
                        checked={!makeDefaultChoice}
                        onChange={() => setMakeDefaultChoice(false)}
                      />
                      No (keep as an alternate appearance)
                    </label>
                  </div>
                )}
              </div>
            )}

            {actionError && <StatusMessage tone="danger">{actionError}</StatusMessage>}
            {actionNote && <StatusMessage tone="success">{actionNote}</StatusMessage>}

            {!creating && detail && (
              <BibleMetadataPanel
                id={detail.id}
                status={detail.status}
                isDefault={detail.is_default}
                rows={[
                  {
                    label: "Character",
                    value:
                      characters.find((c) => c.id === draft.character_id)?.name ??
                      draft.character_id,
                  },
                  { label: "Revision", value: `${detail.revision}` },
                  ...(detail.previous_revision_id
                    ? [{ label: "Revises", value: detail.previous_revision_id }]
                    : []),
                  ...(detail.approval
                    ? [
                        {
                          label: "Approved",
                          value: `${detail.approval.approved_by} on ${detail.approval.approved_at}${detail.approval.change_summary ? ` -- ${detail.approval.change_summary}` : ""}`,
                        },
                      ]
                    : []),
                  ...(detail.identity_lock
                    ? [
                        {
                          label: "Identity Lock",
                          value: `Locked -- reproduced by take ${detail.identity_lock.locked_by_take_id}`,
                        },
                      ]
                    : []),
                ]}
              />
            )}

            <div className="character-appearance-form">
              <FormField label="Name" htmlFor="appearance-name" required>
                <TextInput
                  id="appearance-name"
                  value={draft.name}
                  onChange={(event) => updateDraft("name", event.target.value)}
                />
              </FormField>

              {creating && (
                <FormField
                  label="Character"
                  htmlFor="appearance-character"
                  description="Which Character this Appearance Bible describes -- one Character, one canonical Appearance Bible."
                  required
                >
                  <select
                    id="appearance-character"
                    className="numeria-text-input"
                    value={draft.character_id}
                    onChange={(event) => updateDraft("character_id", event.target.value)}
                  >
                    <option value="">-- select --</option>
                    {characters.map((character) => (
                      <option key={character.id} value={character.id}>
                        {character.name}
                      </option>
                    ))}
                  </select>
                </FormField>
              )}

              <div className="character-appearance-form-grid">
                <FormField label="Hair" htmlFor="appearance-hair">
                  <TextInput
                    id="appearance-hair"
                    value={draft.hair}
                    onChange={(event) => updateDraft("hair", event.target.value)}
                  />
                </FormField>
                <FormField label="Eyes" htmlFor="appearance-eyes">
                  <TextInput
                    id="appearance-eyes"
                    value={draft.eyes}
                    onChange={(event) => updateDraft("eyes", event.target.value)}
                  />
                </FormField>
                <FormField label="Face Shape" htmlFor="appearance-face-shape">
                  <TextInput
                    id="appearance-face-shape"
                    value={draft.face_shape}
                    onChange={(event) => updateDraft("face_shape", event.target.value)}
                  />
                </FormField>
                <FormField label="Build" htmlFor="appearance-build">
                  <TextInput
                    id="appearance-build"
                    value={draft.build}
                    onChange={(event) => updateDraft("build", event.target.value)}
                  />
                </FormField>
                <FormField label="Height" htmlFor="appearance-height">
                  <select
                    id="appearance-height"
                    className="numeria-text-input"
                    value={draft.height}
                    onChange={(event) => updateDraft("height", event.target.value)}
                  >
                    <option value="">-- select --</option>
                    {HEIGHT_CATEGORIES.map((option) => (
                      <option key={option} value={option}>
                        {option}
                      </option>
                    ))}
                  </select>
                </FormField>
                <FormField
                  label="Skin Tone"
                  htmlFor="appearance-skin-tone"
                  description="Freeform -- the suggestions below are v1.9.0's advisory governed vocabulary, not a requirement."
                >
                  <TextInput
                    id="appearance-skin-tone"
                    list="appearance-skin-tone-options"
                    value={draft.skin_tone}
                    onChange={(event) => updateDraft("skin_tone", event.target.value)}
                  />
                  <datalist id="appearance-skin-tone-options">
                    {(vocabulary?.fields.skin_tone ?? []).map((option) => (
                      <option key={option} value={option} />
                    ))}
                  </datalist>
                </FormField>
                <FormField label="Smile" htmlFor="appearance-smile">
                  <TextInput
                    id="appearance-smile"
                    value={draft.smile}
                    onChange={(event) => updateDraft("smile", event.target.value)}
                  />
                </FormField>
              </div>

              <FormField
                label="Expression Range"
                htmlFor="appearance-expression-range"
                description="Comma-separated (e.g. 'Curious, Determined, Joyful')."
              >
                <TextInput
                  id="appearance-expression-range"
                  value={listToText(draft.expression_range)}
                  onChange={(event) =>
                    updateDraft("expression_range", textToList(event.target.value))
                  }
                />
              </FormField>

              <FormField
                label="Signature Accessories"
                htmlFor="appearance-accessories"
                description="Optional, comma-separated (e.g. 'Silver Delta Necklace, Detective Hat')."
              >
                <TextInput
                  id="appearance-accessories"
                  value={listToText(draft.accessories)}
                  onChange={(event) =>
                    updateDraft("accessories", textToList(event.target.value))
                  }
                />
              </FormField>

              <FormField
                label="Forbidden Traits"
                htmlFor="appearance-forbidden"
                description="Optional, comma-separated -- what must never appear (e.g. 'No Beard, No Glasses')."
              >
                <TextInput
                  id="appearance-forbidden"
                  value={listToText(draft.forbidden)}
                  onChange={(event) => updateDraft("forbidden", textToList(event.target.value))}
                />
              </FormField>

              <FormField label="Description" htmlFor="appearance-description">
                <TextInput
                  id="appearance-description"
                  value={draft.description ?? ""}
                  onChange={(event) =>
                    updateDraft("description", event.target.value || null)
                  }
                />
              </FormField>

              <h3 className="character-appearance-section-heading">
                Diversity Attributes
              </h3>
              <p className="character-appearance-section-description">
                Optional -- what makes this Character's cast presence distinct
                and inclusive. Entirely separate from IP-protected identity:
                see the Character Identity Lock note below once this
                Appearance is published.
              </p>

              <div className="character-appearance-form-grid">
                <FormField label="Hair Texture" htmlFor="appearance-hair-texture">
                  <select
                    id="appearance-hair-texture"
                    className="numeria-text-input"
                    value={draft.diversity_attributes.hair_texture}
                    onChange={(event) =>
                      updateDiversityDraft("hair_texture", event.target.value)
                    }
                  >
                    <option value="">-- unspecified --</option>
                    {(vocabulary?.fields.hair_texture ?? []).map((option) => (
                      <option key={option} value={option}>
                        {option}
                      </option>
                    ))}
                  </select>
                </FormField>
                <FormField label="Body Type" htmlFor="appearance-body-type">
                  <select
                    id="appearance-body-type"
                    className="numeria-text-input"
                    value={draft.diversity_attributes.body_type}
                    onChange={(event) =>
                      updateDiversityDraft("body_type", event.target.value)
                    }
                  >
                    <option value="">-- unspecified --</option>
                    {(vocabulary?.fields.body_type ?? []).map((option) => (
                      <option key={option} value={option}>
                        {option}
                      </option>
                    ))}
                  </select>
                </FormField>
                {/*  v1.9.0 -- "Character Diversity Attributes"
                 *  (extension). Two more closed-vocabulary pickers,
                 *  same select pattern as Hair Texture/Body Type
                 *  above -- both fields are brand new, so (unlike
                 *  Skin Tone below) there's no pre-existing freeform
                 *  data a native <select> could silently clobber. */}
                <FormField label="Eye Shape" htmlFor="appearance-eye-shape">
                  <select
                    id="appearance-eye-shape"
                    className="numeria-text-input"
                    value={draft.diversity_attributes.eye_shape}
                    onChange={(event) =>
                      updateDiversityDraft("eye_shape", event.target.value)
                    }
                  >
                    <option value="">-- unspecified --</option>
                    {(vocabulary?.fields.eye_shape ?? []).map((option) => (
                      <option key={option} value={option}>
                        {option}
                      </option>
                    ))}
                  </select>
                </FormField>
                <FormField label="Age Range" htmlFor="appearance-age-range">
                  <select
                    id="appearance-age-range"
                    className="numeria-text-input"
                    value={draft.diversity_attributes.age_range}
                    onChange={(event) =>
                      updateDiversityDraft("age_range", event.target.value)
                    }
                  >
                    <option value="">-- unspecified --</option>
                    {(vocabulary?.fields.age_range ?? []).map((option) => (
                      <option key={option} value={option}>
                        {option}
                      </option>
                    ))}
                  </select>
                </FormField>
              </div>

              <h4 className="character-appearance-section-heading">Hair</h4>
              <p className="character-appearance-section-description">
                Color lives on the governed "Hair" field above -- these two
                describe styling, freeform (real hairstyles have far more
                variety than a short enum could honestly hold).
              </p>
              <div className="character-appearance-form-grid">
                <FormField label="Hair Style" htmlFor="appearance-hair-style">
                  <TextInput
                    id="appearance-hair-style"
                    value={draft.diversity_attributes.hair_style}
                    placeholder="e.g. Afro, Braided, Bob, Ponytail"
                    onChange={(event) =>
                      updateDiversityDraft("hair_style", event.target.value)
                    }
                  />
                </FormField>
                <FormField label="Hair Length" htmlFor="appearance-hair-length">
                  <TextInput
                    id="appearance-hair-length"
                    value={draft.diversity_attributes.hair_length}
                    placeholder="e.g. Shoulder Length"
                    onChange={(event) =>
                      updateDiversityDraft("hair_length", event.target.value)
                    }
                  />
                </FormField>
              </div>

              <h4 className="character-appearance-section-heading">
                Facial Features
              </h4>
              <p className="character-appearance-section-description">
                Freeform -- facial structure has far more real variety than
                any short enum could capture without flattening it into
                something reductive.
              </p>
              <div className="character-appearance-form-grid">
                <FormField label="Nose Profile" htmlFor="appearance-nose-profile">
                  <TextInput
                    id="appearance-nose-profile"
                    value={draft.diversity_attributes.nose_profile}
                    onChange={(event) =>
                      updateDiversityDraft("nose_profile", event.target.value)
                    }
                  />
                </FormField>
                <FormField label="Lips" htmlFor="appearance-lips">
                  <TextInput
                    id="appearance-lips"
                    value={draft.diversity_attributes.lips}
                    onChange={(event) =>
                      updateDiversityDraft("lips", event.target.value)
                    }
                  />
                </FormField>
                <FormField label="Jaw Shape" htmlFor="appearance-jaw-shape">
                  <TextInput
                    id="appearance-jaw-shape"
                    value={draft.diversity_attributes.jaw_shape}
                    onChange={(event) =>
                      updateDiversityDraft("jaw_shape", event.target.value)
                    }
                  />
                </FormField>
                <FormField label="Cheekbones" htmlFor="appearance-cheekbones">
                  <TextInput
                    id="appearance-cheekbones"
                    value={draft.diversity_attributes.cheekbones}
                    onChange={(event) =>
                      updateDiversityDraft("cheekbones", event.target.value)
                    }
                  />
                </FormField>
                <FormField label="Freckles" htmlFor="appearance-freckles">
                  <TextInput
                    id="appearance-freckles"
                    value={draft.diversity_attributes.freckles}
                    placeholder="e.g. Light scatter across nose"
                    onChange={(event) =>
                      updateDiversityDraft("freckles", event.target.value)
                    }
                  />
                </FormField>
                <FormField label="Facial Hair" htmlFor="appearance-facial-hair">
                  <TextInput
                    id="appearance-facial-hair"
                    value={draft.diversity_attributes.facial_hair}
                    placeholder="e.g. Full Beard, Clean Shaven"
                    onChange={(event) =>
                      updateDiversityDraft("facial_hair", event.target.value)
                    }
                  />
                </FormField>
              </div>

              <FormField
                label="Disability Representation"
                htmlFor="appearance-disability-traits"
                description="Optional, comma-separated (e.g. 'wheelchair user, hearing aid')."
              >
                <TextInput
                  id="appearance-disability-traits"
                  value={listToText(draft.diversity_attributes.disability_traits)}
                  onChange={(event) =>
                    updateDiversityDraft(
                      "disability_traits",
                      textToList(event.target.value),
                    )
                  }
                />
              </FormField>

              <FormField
                label="Cultural Signifiers"
                htmlFor="appearance-cultural-signifiers"
                description="Optional, comma-separated (e.g. 'hijab, locs adorned with beads')."
              >
                <TextInput
                  id="appearance-cultural-signifiers"
                  value={listToText(draft.diversity_attributes.cultural_signifiers)}
                  onChange={(event) =>
                    updateDiversityDraft(
                      "cultural_signifiers",
                      textToList(event.target.value),
                    )
                  }
                />
              </FormField>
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
                  emptyMessage="No Artwork Takes have been generated with this Appearance Bible yet."
                />
                {history.length > 1 && (
                  <BibleUsagePanel
                    items={history.map((entry) => ({
                      id: entry.id,
                      label: `Revision ${entry.revision}${entry.id === detail.id ? " (viewing)" : ""}`,
                      status: entry.is_default
                        ? `${entry.status} -- Default`
                        : entry.status === "CANON"
                          ? `${entry.status} -- Archived`
                          : entry.status,
                      statusTone:
                        entry.status === "CANON"
                          ? entry.is_default
                            ? "success"
                            : "neutral"
                          : "warning",
                    }))}
                    emptyMessage="No revision history."
                    title="Version History"
                  />
                )}
                <CharacterReferenceSetSection
                  characterId={detail.fields.character_id}
                  characterName={
                    characters.find((c) => c.id === detail.fields.character_id)?.name ?? ""
                  }
                />
              </>
            )}
          </>
        )}
      </section>
    </div>
  );
}

export default CharacterAppearanceStudio;
