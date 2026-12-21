/** v4.39.0 -- "Hero Identity Studio". Every hero has one identity,
 * edited in one place. This tab is the ONLY editing surface for the
 * Character's governed identity fields (title, role, species,
 * age_range, galaxy, motto) -- targeted, validated Canon writes, no
 * YAML editing, no downstream regeneration.
 *
 * Derived identity facts stay derived: the hero's Primary Concept
 * (REPRESENTED_BY), Home (Location residency), and Status render
 * read-only with their real sources named -- duplicating them onto
 * the Character would create a second source of truth, the exact
 * disease this Studio exists to cure.
 *
 * Identity vs Appearance: what the hero looks like lives in the
 * Character Appearance Studio (v1.2.0+); nothing visual is edited
 * here. */

import { useEffect, useMemo, useState } from "react";

import type { CanonEntity } from "../../../../api";
import {
  applyHeroIdentity,
  getIdentityVocabulary,
  type HeroIdentityField,
  type HeroIdentityVocabulary,
} from "../../../../api/heroIdentity";

import { Badge, Button } from "../../../../components/ui";

import { resolveHeroHome } from "../../../WorldStudio/locationAtlas";

import "./HeroIdentityStudio.css";

function readText(value: unknown): string {
  return typeof value === "string" ? value : "";
}

/** The hero's Primary Mathematical Concept -- resolved through the
 * real REPRESENTED_BY edge, never a duplicated field. */
function resolveRepresentedConcept(
  hero: CanonEntity,
  entities: CanonEntity[],
): CanonEntity | null {
  for (const entity of entities) {
    if (entity.type !== "REPRESENTED_BY") continue;
    const target = entity.data.target as { id?: string } | undefined;
    if (target?.id !== hero.id) continue;
    const source = entity.data.source as { id?: string } | undefined;
    if (!source?.id) continue;
    const concept = entities.find((e) => e.id === source.id);
    if (concept) return concept;
  }
  return null;
}

const REQUIRED_FIELDS: {
  key: "title" | "role" | "age_range";
  label: string;
}[] = [
  { key: "title", label: "Title" },
  { key: "role", label: "Role" },
  { key: "age_range", label: "Age Range" },
];

export default function HeroIdentityStudio({
  hero,
  entities,
  onSaved,
}: {
  hero: CanonEntity;
  entities: CanonEntity[];
  onSaved: () => void;
}) {
  const [vocabulary, setVocabulary] =
    useState<HeroIdentityVocabulary | null>(null);
  const [form, setForm] = useState({
    title: readText(hero.data.title),
    role: readText(hero.data.role),
    species: readText(hero.data.species),
    age_range: readText(hero.data.age_range),
    galaxy: readText(hero.data.galaxy),
    motto: readText(
      (hero.data.presence as { motto?: string } | undefined)?.motto,
    ),
  });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [savedFields, setSavedFields] = useState<string[]>([]);

  useEffect(() => {
    setForm({
      title: readText(hero.data.title),
      role: readText(hero.data.role),
      species: readText(hero.data.species),
      age_range: readText(hero.data.age_range),
      galaxy: readText(hero.data.galaxy),
      motto: readText(
        (hero.data.presence as { motto?: string } | undefined)?.motto,
      ),
    });
    setError("");
    setSavedFields([]);
  }, [hero]);

  useEffect(() => {
    getIdentityVocabulary()
      .then(setVocabulary)
      .catch(() => {
        // Vocabulary degrades to text display; saving age/galaxy
        // still validates server-side.
      });
  }, []);

  const original = {
    title: readText(hero.data.title),
    role: readText(hero.data.role),
    species: readText(hero.data.species),
    age_range: readText(hero.data.age_range),
    galaxy: readText(hero.data.galaxy),
    motto: readText(
      (hero.data.presence as { motto?: string } | undefined)?.motto,
    ),
  };

  const changed = (
    Object.keys(form) as (keyof typeof form)[]
  ).filter((key) => form[key] !== original[key] && form[key].trim());

  const missing = REQUIRED_FIELDS.filter(
    (field) => !form[field.key].trim(),
  );

  const concept = useMemo(
    () => resolveRepresentedConcept(hero, entities),
    [hero, entities],
  );
  const home = useMemo(
    () => resolveHeroHome(hero, entities),
    [hero, entities],
  );

  async function save() {
    setSaving(true);
    setError("");
    setSavedFields([]);
    const applied: string[] = [];
    try {
      for (const key of changed) {
        const field: HeroIdentityField =
          key === "motto" ? "presence.motto" : key;
        const result = await applyHeroIdentity(
          hero.id,
          field,
          form[key],
        );
        if (!result.applied) {
          setError(result.diagnostics.join(" "));
          return;
        }
        applied.push(field);
      }
      setSavedFields(applied);
      onSaved();
    } catch (exc) {
      setError(exc instanceof Error ? exc.message : "Save failed.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="hero-identity">
      <header className="hero-identity-header">
        <div>
          <h3>Hero Identity</h3>
          <p>
            One identity, edited in one place. Every field below
            writes governed Canon directly -- no YAML, no downstream
            regeneration.
          </p>
        </div>
        <div className="hero-identity-completion">
          {missing.length === 0 ? (
            <Badge tone="success">Identity complete</Badge>
          ) : (
            <>
              <Badge tone="warning">
                {REQUIRED_FIELDS.length - missing.length} of{" "}
                {REQUIRED_FIELDS.length} required fields
              </Badge>
              <small>
                Missing:{" "}
                {missing.map((field) => field.label).join(", ")}
              </small>
            </>
          )}
        </div>
      </header>

      {savedFields.length > 0 && (
        <p className="hero-identity-saved">
          ✓ Saved to Canon: {savedFields.join(", ")}
        </p>
      )}
      {error && <p className="hero-identity-error">{error}</p>}

      <section className="hero-identity-form">
        <label>
          Title
          <input
            value={form.title}
            onChange={(e) =>
              setForm({ ...form, title: e.target.value })
            }
            placeholder="e.g. The Direction Scout"
          />
        </label>

        <label>
          Role
          <input
            value={form.role}
            onChange={(e) =>
              setForm({ ...form, role: e.target.value })
            }
            placeholder="e.g. Guardian of Direction and Magnitude"
          />
        </label>

        <label>
          Age Range (governed vocabulary)
          <select
            value={form.age_range}
            onChange={(e) =>
              setForm({ ...form, age_range: e.target.value })
            }
          >
            <option value="">Not set -- never guessed</option>
            {(vocabulary?.age_ranges ?? []).map((range) => (
              <option key={range} value={range}>
                {range}
              </option>
            ))}
          </select>
        </label>

        <label>
          Species
          <input
            value={form.species}
            onChange={(e) =>
              setForm({ ...form, species: e.target.value })
            }
            placeholder="e.g. Numerian"
          />
        </label>

        <label>
          Home Galaxy
          <select
            value={form.galaxy}
            onChange={(e) =>
              setForm({ ...form, galaxy: e.target.value })
            }
          >
            <option value="">Not set</option>
            {(vocabulary?.galaxies ?? [form.galaxy])
              .filter(Boolean)
              .map((slug) => (
                <option key={slug} value={slug}>
                  {slug}
                </option>
              ))}
          </select>
        </label>

        <label>
          Guardian Motto (presence)
          <input
            value={form.motto}
            onChange={(e) =>
              setForm({ ...form, motto: e.target.value })
            }
            placeholder="The hero's governed motto"
          />
        </label>
      </section>

      {changed.includes("age_range") && (
        <p className="hero-identity-impact">
          Changing Age Range may affect artwork prompts, voice
          generation, story drafting, animation, and reader
          presentation. Nothing regenerates automatically -- existing
          assets stay untouched until you regenerate them.
        </p>
      )}

      <div className="hero-identity-actions">
        <Button requires="canon.write"
          onClick={() => void save()}
          disabled={saving || changed.length === 0}
        >
          {saving
            ? "Validating..."
            : changed.length > 0
              ? `Save ${changed.length} ${
                  changed.length === 1 ? "field" : "fields"
                }`
              : "No changes"}
        </Button>
      </div>

      <section className="hero-identity-derived">
        <h4>Resolved from Canon (edited at the source)</h4>
        <dl>
          <div>
            <dt>Primary Mathematical Concept</dt>
            <dd>
              {concept ? concept.name : "No REPRESENTED_BY edge yet"}
              <small> — REPRESENTED_BY relationship</small>
            </dd>
          </div>
          <div>
            <dt>Home</dt>
            <dd>
              {home ? home.name : "No Location names this hero yet"}
              <small> — Location guardian / primary_resident</small>
            </dd>
          </div>
          <div>
            <dt>Status</dt>
            <dd>
              {readText(hero.data.status) || "—"}
              <small> — Canon lifecycle</small>
            </dd>
          </div>
        </dl>
      </section>

      <section className="hero-identity-consumers">
        <h4>Used by</h4>
        <p>
          Story Architect (age-aware drafting, wired) · Chapter
          Writing grounding · Artwork prompts · Voice generation ·
          Animation · Reader experiences — all resolve this one
          governed identity; none stores a duplicate.
        </p>
      </section>
    </div>
  );
}
